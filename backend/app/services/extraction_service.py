"""Extraction pipeline — OCR + LLM + Rule Engine + Registry/Review-Queue.

상태 전이 (FILE_STATUS_*):
  uploaded → processing → extracted → confirmed     (auto-confirm 성공)
  uploaded → processing → extracted → needs_review  (Rule Engine 이 거부)
  uploaded → processing → error                     (어디서든 실패; last_error 기록)

dedup 경로는 upload_service 에서 곧장 'needs_review' 로 끝나므로 본 함수가 호출되지 않는다.

TODO(3차 — Celery 전환):
- BackgroundTasks 는 단일 프로세스 메모리 큐다. 워크로드가 동시 업로드 5+/분 또는
  처리 시간 평균 10s+ 가 되면 Celery (또는 RQ/Dramatiq) 로 분리한다.
- 그 경우 본 함수를 ``@celery_app.task`` 로 래핑하고 라우터에서
  ``run_extraction_pipeline.delay(document_file_id)`` 로 호출하면 된다.
- 자세한 트리거 조건과 마이그레이션 노트는 docs/extensions.md 참고.
"""
from __future__ import annotations

import logging

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.audit_log import audit
from app.db.models.document_file import (
    DocumentFile,
    FILE_STATUS_CONFIRMED,
    FILE_STATUS_ERROR,
    FILE_STATUS_EXTRACTED,
    FILE_STATUS_NEEDS_REVIEW,
    FILE_STATUS_PROCESSING,
    FILE_STATUS_UPLOADED,
)
from app.db.models.document_type import DocumentType
from app.db.models.review_queue import (
    DocumentReviewQueue,
    REVIEW_STATUS_PENDING,
)
from app.db.session import SessionLocal
from app.providers.llm import get_llm_provider
from app.providers.ocr import get_ocr_provider
from app.providers.storage import get_storage_provider
from app.schemas.extraction import DocumentTypeHint, ExtractionResult
from app.services import registry_service, rule_engine

logger = logging.getLogger(__name__)


_TERMINAL_STATES = {
    FILE_STATUS_CONFIRMED,
    FILE_STATUS_NEEDS_REVIEW,
    FILE_STATUS_ERROR,
}


def _load_document_type_hints(session: Session) -> list[DocumentTypeHint]:
    rows = (
        session.execute(select(DocumentType).where(DocumentType.active.is_(True)))
        .scalars()
        .all()
    )
    return [
        DocumentTypeHint(code=r.code, name=r.name, keywords=list(r.keywords or []))
        for r in rows
    ]


def run_extraction_pipeline(document_file_id: int) -> None:
    """BackgroundTasks entry point. 순수 동기 함수."""
    with SessionLocal() as session:
        df = session.get(DocumentFile, document_file_id)
        if df is None:
            logger.error("extraction: document_file id=%s not found", document_file_id)
            return

        prev = df.upload_status
        df.upload_status = FILE_STATUS_PROCESSING
        df.last_error = None
        session.commit()
        audit("document_file.status", id=df.id, before=prev, after=FILE_STATUS_PROCESSING)

        error_message: str | None = None
        try:
            extraction = _run_ocr_and_llm(session, df)

            # processing → extracted
            df.upload_status = FILE_STATUS_EXTRACTED
            session.commit()
            audit(
                "document_file.status",
                id=df.id,
                before=FILE_STATUS_PROCESSING,
                after=FILE_STATUS_EXTRACTED,
                doc_type_code=extraction.document_type_code,
                confidence=extraction.confidence,
            )

            # Rule engine 분기
            decision = rule_engine.evaluate(session, extraction)
            if decision.auto_confirm:
                registry_service.register_confirmed(
                    session, df=df, extraction=extraction, decision=decision
                )
                df.upload_status = FILE_STATUS_CONFIRMED
            else:
                registry_service.send_to_review_queue(
                    session, df=df, extraction=extraction, reasons=decision.reasons
                )
                df.upload_status = FILE_STATUS_NEEDS_REVIEW
            session.commit()
            audit(
                "document_file.status",
                id=df.id,
                before=FILE_STATUS_EXTRACTED,
                after=df.upload_status,
                auto_confirm=decision.auto_confirm,
                reason_count=len(decision.reasons),
            )
        except Exception as exc:  # noqa: BLE001
            session.rollback()
            error_message = f"{type(exc).__name__}: {exc}"
            logger.exception(
                "extraction failed id=%s: %s", document_file_id, error_message
            )
        finally:
            df_final = session.get(DocumentFile, document_file_id)
            if df_final is not None and df_final.upload_status not in _TERMINAL_STATES:
                df_final.upload_status = FILE_STATUS_ERROR
                df_final.last_error = (
                    error_message or "pipeline did not reach a terminal state"
                )
                session.commit()
                audit(
                    "document_file.status",
                    id=df_final.id,
                    before=FILE_STATUS_PROCESSING,
                    after=FILE_STATUS_ERROR,
                    reason=df_final.last_error,
                )


def _run_ocr_and_llm(session: Session, df: DocumentFile) -> ExtractionResult:
    settings = get_settings()
    storage = get_storage_provider()
    ocr = get_ocr_provider()
    llm = get_llm_provider()

    abs_path = storage.absolute_path(df.stored_path)
    ocr_result = ocr.extract(abs_path, mime_type=df.mime_type)
    df.ocr_text = ocr_result.text
    df.ocr_pages = ocr_result.to_dict()
    df.page_count = ocr_result.page_count
    session.commit()
    logger.info(
        "OCR done id=%s pages=%d text_len=%d",
        df.id, ocr_result.page_count, len(ocr_result.text),
    )

    if ocr_result.page_count > settings.max_page_count:
        raise ValueError(
            f"OCR 결과 페이지 수 {ocr_result.page_count} 가 한도 "
            f"{settings.max_page_count} 페이지를 초과합니다."
        )

    hints = _load_document_type_hints(session)
    extraction = llm.extract(ocr_text=ocr_result.text, document_type_hints=hints)
    df.extraction_json = extraction.model_dump(mode="json")
    session.commit()
    logger.info(
        "LLM done id=%s doc_type_code=%s confidence=%s reasons=%d",
        df.id, extraction.document_type_code,
        extraction.confidence, len(extraction.needs_review_reasons),
    )
    return extraction


def reschedule(session: Session, document_file_id: int) -> DocumentFile:
    """retry 엔드포인트용. error / needs_review 상태 row 를 재처리한다.

    - 보류 중인 review_queue row 는 삭제 (재추출 결과로 새 row 가 생성됨).
    - extraction_json / ocr_text 초기화.
    - status='uploaded' 로 되돌리고 BackgroundTask 는 호출자가 등록.

    ``confirmed`` / ``processing`` / ``uploaded`` / ``extracted`` 상태는 409.
    """
    df = session.get(DocumentFile, document_file_id)
    if df is None:
        raise LookupError(f"document_file id={document_file_id} not found")
    if df.upload_status not in {FILE_STATUS_ERROR, FILE_STATUS_NEEDS_REVIEW}:
        raise ValueError(
            f"retry not allowed for status={df.upload_status!r} "
            "(error 또는 needs_review 상태에서만 가능)"
        )

    pending = (
        session.execute(
            select(DocumentReviewQueue).where(
                DocumentReviewQueue.document_file_id == document_file_id,
                DocumentReviewQueue.review_status == REVIEW_STATUS_PENDING,
            )
        )
        .scalars()
        .all()
    )
    for rq in pending:
        session.delete(rq)
        audit("review_queue.deleted", id=rq.id, reason="retry")

    prev = df.upload_status
    df.upload_status = FILE_STATUS_UPLOADED
    df.last_error = None
    df.extraction_json = None
    session.commit()
    session.refresh(df)
    audit(
        "document_file.status",
        id=df.id, before=prev, after=FILE_STATUS_UPLOADED, reason="retry",
    )
    return df

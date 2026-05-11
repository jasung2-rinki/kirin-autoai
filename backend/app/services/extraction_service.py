"""Extraction pipeline — OCR + LLM (FastAPI BackgroundTasks 진입점).

상태 전이:
  uploaded → processing → extracted          (성공)
  uploaded → processing → error              (어디서든 실패 — last_error 기록)

NOTE: ``needs_review`` 전이는 commit 4b 의 Rule Engine 이 ``extracted`` row 를 받아
처리한다. 4a 의 파이프라인은 ``extracted`` 까지만 책임진다.

TODO(3차 확장 — Celery 전환):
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
    FILE_STATUS_ERROR,
    FILE_STATUS_EXTRACTED,
    FILE_STATUS_PROCESSING,
    FILE_STATUS_UPLOADED,
)
from app.db.models.document_type import DocumentType
from app.db.session import SessionLocal
from app.providers.llm import get_llm_provider
from app.providers.ocr import get_ocr_provider
from app.providers.storage import get_storage_provider
from app.schemas.extraction import DocumentTypeHint

logger = logging.getLogger(__name__)


_TERMINAL_STATES = {FILE_STATUS_EXTRACTED, FILE_STATUS_ERROR}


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
    """BackgroundTasks entry point. 순수 동기 함수.

    예외는 내부에서 흡수해 row 상태를 ``error`` 로 기록한다. ``finally`` 에서
    터미널 상태 (extracted/error) 도달을 보장한다.
    """
    with SessionLocal() as session:
        df = session.get(DocumentFile, document_file_id)
        if df is None:
            logger.error("extraction: document_file id=%s not found", document_file_id)
            return

        prev_status = df.upload_status
        df.upload_status = FILE_STATUS_PROCESSING
        df.last_error = None
        session.commit()
        audit(
            "document_file.status",
            id=df.id, before=prev_status, after=FILE_STATUS_PROCESSING,
        )

        error_message: str | None = None
        try:
            _process(session, df)
            df.upload_status = FILE_STATUS_EXTRACTED
            session.commit()
            audit(
                "document_file.status",
                id=df.id,
                before=FILE_STATUS_PROCESSING,
                after=FILE_STATUS_EXTRACTED,
                doc_type_code=(df.extraction_json or {}).get("document_type_code"),
                confidence=(df.extraction_json or {}).get("confidence"),
            )
        except Exception as exc:  # noqa: BLE001
            session.rollback()
            error_message = f"{type(exc).__name__}: {exc}"
            logger.exception(
                "extraction failed id=%s: %s", document_file_id, error_message
            )
        finally:
            # 어떤 경로로 빠져나오든 row 가 'processing' 으로 남지 않도록 가드.
            df_final = session.get(DocumentFile, document_file_id)
            if df_final is not None and df_final.upload_status not in _TERMINAL_STATES:
                df_final.upload_status = FILE_STATUS_ERROR
                df_final.last_error = error_message or "pipeline did not reach a terminal state"
                session.commit()
                audit(
                    "document_file.status",
                    id=df_final.id,
                    before=FILE_STATUS_PROCESSING,
                    after=FILE_STATUS_ERROR,
                    reason=df_final.last_error,
                )


def _process(session: Session, df: DocumentFile) -> None:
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

    # 페이지 수 한도 — 업로드 시 한 번 봤지만 OCR 후 정확히 다시 검사.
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


def reschedule(session: Session, document_file_id: int) -> DocumentFile:
    """retry 엔드포인트용. row 를 'uploaded' 로 되돌린 뒤 호출자가 background task 재등록.

    error / needs_review (4b 이후) 상태에서만 허용한다. 이미 처리 중이거나 confirmed 면 거부.
    """
    df = session.get(DocumentFile, document_file_id)
    if df is None:
        raise LookupError(f"document_file id={document_file_id} not found")
    if df.upload_status not in {FILE_STATUS_ERROR, "needs_review"}:
        raise ValueError(
            f"retry not allowed for status={df.upload_status!r} "
            "(error 또는 needs_review 상태에서만 가능)"
        )
    prev = df.upload_status
    df.upload_status = FILE_STATUS_UPLOADED
    df.last_error = None
    session.commit()
    session.refresh(df)
    audit(
        "document_file.status",
        id=df.id, before=prev, after=FILE_STATUS_UPLOADED, reason="retry",
    )
    return df

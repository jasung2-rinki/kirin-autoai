"""Upload service — 파일 크기 검증 → file-hash dedup → 저장 → row 생성.

dedup 규칙 (commit 4b):
- POST /uploads 시 file_sha256 이 동일하고 ``extraction_json`` 이 이미 채워진 row 가
  있으면, 새 row 를 만들되 다음을 적용한다:
    * stored_path: 기존 파일 경로를 재사용 (디스크 중복 저장 X).
    * ocr_text / ocr_pages / extraction_json: 기존 row 의 값 복사.
    * upload_status: 'needs_review' (OCR/LLM 호출 없이 즉시).
    * review_queue 에 사유와 함께 row 생성.
- 기존 row 가 'error' 또는 아직 extraction_json 이 없는 상태이면 dedup 을 적용하지 않고
  정상 경로로 진행 (재시도 의도로 본다).

이 규칙은 명백한 중복은 차단하면서도 '갱신 파일과 해시가 우연히 같을 수 있음' 이라는
모서리 케이스를 담당자가 검토 후 정당히 재업로드로 처리할 수 있게 한다.
"""
from __future__ import annotations

import hashlib
import logging
from io import BytesIO

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.audit_log import audit
from app.db.models.document_file import (
    DocumentFile,
    FILE_STATUS_NEEDS_REVIEW,
    FILE_STATUS_UPLOADED,
)
from app.db.models.review_queue import (
    DocumentReviewQueue,
    REVIEW_STATUS_PENDING,
)
from app.providers.storage import get_storage_provider

logger = logging.getLogger(__name__)


class UploadValidationError(ValueError):
    """업로드 사전 검증 실패. 라우터가 400 으로 변환."""


def _count_pdf_pages(data: bytes) -> int | None:
    try:
        from pypdf import PdfReader

        reader = PdfReader(BytesIO(data))
        return len(reader.pages)
    except Exception as exc:  # noqa: BLE001
        logger.warning("page count probe failed: %s", exc)
        return None


def _find_dedup_target(session: Session, sha256: str) -> DocumentFile | None:
    """동일 sha256 + 추출 완료된 row 중 최신 1건. 없으면 None."""
    return session.execute(
        select(DocumentFile)
        .where(
            DocumentFile.file_sha256 == sha256,
            DocumentFile.extraction_json.is_not(None),
        )
        .order_by(DocumentFile.id.desc())
        .limit(1)
    ).scalar_one_or_none()


def create_upload(
    session: Session,
    *,
    original_filename: str,
    content_type: str | None,
    data: bytes,
    uploaded_by: str | None = None,
) -> DocumentFile:
    """파일을 저장하고 document_files row 를 생성한다.

    반환된 DocumentFile.upload_status 는:
      - 일반 경로: 'uploaded'  → 라우터가 BackgroundTask 스케줄.
      - dedup 경로: 'needs_review' → 라우터는 스케줄하지 않음.
    """
    settings = get_settings()
    size = len(data)
    if size == 0:
        raise UploadValidationError("빈 파일은 업로드할 수 없습니다.")
    if size > settings.max_upload_size_bytes:
        raise UploadValidationError(
            f"파일 크기 {size} bytes 가 한도 {settings.max_upload_size_bytes} bytes 를 초과합니다."
        )

    page_count: int | None = None
    suffix = original_filename.lower().rsplit(".", 1)[-1] if "." in original_filename else ""
    if suffix == "pdf" or (content_type or "").lower() == "application/pdf":
        page_count = _count_pdf_pages(data)
        if page_count is not None and page_count > settings.max_page_count:
            raise UploadValidationError(
                f"PDF 페이지 수 {page_count} 가 한도 {settings.max_page_count} 페이지를 초과합니다."
            )

    sha256 = hashlib.sha256(data).hexdigest()

    # ----- dedup path -----
    existing = _find_dedup_target(session, sha256)
    if existing is not None:
        df = DocumentFile(
            original_filename=original_filename,
            stored_path=existing.stored_path,  # 같은 파일을 재참조 (디스크 절약)
            mime_type=content_type,
            file_sha256=sha256,
            file_size_bytes=size,
            page_count=existing.page_count or page_count,
            uploaded_by=uploaded_by,
            upload_status=FILE_STATUS_NEEDS_REVIEW,
            ocr_text=existing.ocr_text,
            ocr_pages=existing.ocr_pages,
            extraction_json=existing.extraction_json,
        )
        session.add(df)
        session.commit()
        session.refresh(df)

        reason = (
            f"동일 파일 재업로드 (sha256 일치, 기존 document_file id={existing.id}). "
            "갱신본이라면 확정, 실수면 반려하세요."
        )
        rq = DocumentReviewQueue(
            document_file_id=df.id,
            extracted_json=existing.extraction_json or {},
            review_status=REVIEW_STATUS_PENDING,
            review_reason=reason,
        )
        session.add(rq)
        session.commit()

        audit(
            "document_file.dedup",
            new_id=df.id,
            existing_id=existing.id,
            sha256=sha256[:16],
        )
        audit(
            "document_file.status",
            id=df.id,
            before=None,
            after=FILE_STATUS_NEEDS_REVIEW,
            reason="dedup",
        )
        return df

    # ----- normal path -----
    storage = get_storage_provider()
    stored = storage.save(original_filename=original_filename, data=data)

    df = DocumentFile(
        original_filename=original_filename,
        stored_path=stored.stored_path,
        mime_type=content_type,
        file_sha256=stored.sha256,
        file_size_bytes=stored.size_bytes,
        page_count=page_count,
        uploaded_by=uploaded_by,
        upload_status=FILE_STATUS_UPLOADED,
    )
    session.add(df)
    session.commit()
    session.refresh(df)

    audit(
        "document_file.created",
        id=df.id,
        sha256=stored.sha256[:16],
        size_bytes=size,
        page_count=page_count,
        status=FILE_STATUS_UPLOADED,
    )
    return df

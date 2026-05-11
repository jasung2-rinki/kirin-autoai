"""Upload service — 파일 크기 검증 → 저장 → document_files row 생성.

이 단계에서는 dedup 을 수행하지 않는다. 동일 sha256 의 파일이 이미 있어도 새 row 를 만든다.
중복 처리 규칙은 commit 4b 의 Rule Engine 에서 일괄 결정한다.
"""
from __future__ import annotations

import io
import logging
from io import BytesIO

from sqlalchemy.orm import Session

from app.config import get_settings
from app.core.audit_log import audit
from app.db.models.document_file import DocumentFile, FILE_STATUS_UPLOADED
from app.providers.storage import get_storage_provider

logger = logging.getLogger(__name__)


class UploadValidationError(ValueError):
    """업로드 사전 검증 실패. 라우터가 400 으로 변환."""


def _count_pdf_pages(data: bytes) -> int | None:
    """pypdf 로 PDF 페이지 수를 빠르게 세어 본다. 실패하면 None."""
    try:
        from pypdf import PdfReader

        reader = PdfReader(BytesIO(data))
        return len(reader.pages)
    except Exception as exc:  # noqa: BLE001
        logger.warning("page count probe failed: %s", exc)
        return None


def create_upload(
    session: Session,
    *,
    original_filename: str,
    content_type: str | None,
    data: bytes,
    uploaded_by: str | None = None,
) -> DocumentFile:
    """파일을 저장하고 document_files row 를 생성한다.

    반환되는 DocumentFile.upload_status 는 ``uploaded`` 이며, OCR/LLM 은 background
    task (``run_extraction_pipeline``) 가 수행한다.

    실패 케이스:
    - 파일 size > settings.max_upload_size_bytes → UploadValidationError
    - PDF 페이지 수 > settings.max_page_count → UploadValidationError
      (PDF 페이지 수 계산이 실패하면 OCR 단계에서 다시 확인하므로 여기서는 통과시킨다.)
    """
    settings = get_settings()

    size = len(data)
    if size > settings.max_upload_size_bytes:
        raise UploadValidationError(
            f"파일 크기 {size} bytes 가 한도 {settings.max_upload_size_bytes} bytes 를 초과합니다."
        )
    if size == 0:
        raise UploadValidationError("빈 파일은 업로드할 수 없습니다.")

    page_count: int | None = None
    suffix = original_filename.lower().rsplit(".", 1)[-1] if "." in original_filename else ""
    if suffix == "pdf" or (content_type or "").lower() == "application/pdf":
        page_count = _count_pdf_pages(data)
        if page_count is not None and page_count > settings.max_page_count:
            raise UploadValidationError(
                f"PDF 페이지 수 {page_count} 가 한도 {settings.max_page_count} 페이지를 초과합니다."
            )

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

    # TODO(commit 4b): file_sha256 기준 dedup 규칙은 Rule Engine 단계에서 일괄 처리.
    return df

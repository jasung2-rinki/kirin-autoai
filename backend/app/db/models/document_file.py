from __future__ import annotations

from typing import Any

from sqlalchemy import JSON, BigInteger, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.models._mixins import TimestampMixin


# 파일 처리 상태 (설계서 2장)
FILE_STATUS_UPLOADED = "uploaded"
FILE_STATUS_PROCESSING = "processing"
FILE_STATUS_EXTRACTED = "extracted"
FILE_STATUS_NEEDS_REVIEW = "needs_review"
FILE_STATUS_CONFIRMED = "confirmed"
FILE_STATUS_ERROR = "error"

ALL_FILE_STATUSES = (
    FILE_STATUS_UPLOADED,
    FILE_STATUS_PROCESSING,
    FILE_STATUS_EXTRACTED,
    FILE_STATUS_NEEDS_REVIEW,
    FILE_STATUS_CONFIRMED,
    FILE_STATUS_ERROR,
)


class DocumentFile(Base, TimestampMixin):
    """업로드된 원본 파일 + OCR/추출 결과를 모두 보관한다."""

    __tablename__ = "document_files"

    id: Mapped[int] = mapped_column(primary_key=True)
    original_filename: Mapped[str] = mapped_column(String(512), nullable=False)
    stored_path: Mapped[str] = mapped_column(String(1024), nullable=False)
    mime_type: Mapped[str | None] = mapped_column(String(128), nullable=True)
    # SHA-256 hex digest. 동일 파일 재업로드 dedup 에 사용 (commit 4b).
    file_sha256: Mapped[str | None] = mapped_column(String(64), nullable=True, index=True)
    file_size_bytes: Mapped[int | None] = mapped_column(BigInteger, nullable=True)
    page_count: Mapped[int | None] = mapped_column(Integer, nullable=True)
    uploaded_by: Mapped[str | None] = mapped_column(String(128), nullable=True)
    # uploaded / processing / extracted / needs_review / confirmed / error
    upload_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=FILE_STATUS_UPLOADED, server_default=FILE_STATUS_UPLOADED, index=True
    )
    # OCR 또는 PDF 텍스트 레이어 추출 결과 원문
    ocr_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    # 페이지별 텍스트. {"pages": [{"index": 0, "text": "..."}, ...]}
    ocr_pages: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    # LLM 추출 원본 JSON (구조화 결과 + confidence + needs_review_reasons)
    extraction_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    # 처리 중 발생한 마지막 에러 메시지
    last_error: Mapped[str | None] = mapped_column(Text, nullable=True)

    # 2차 확장 자리:
    # TODO(2차): ocr_provider_used (어떤 provider 가 결과를 만들었는지), llm_provider_used,
    #            ocr_quality_score, alternative_extractions (JSON, 다중 provider 비교용)

from __future__ import annotations

from datetime import datetime
from typing import Any

from sqlalchemy import JSON, DateTime, ForeignKey, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.models._mixins import TimestampMixin


REVIEW_STATUS_PENDING = "pending"
REVIEW_STATUS_CONFIRMED = "confirmed"
REVIEW_STATUS_REJECTED = "rejected"

ALL_REVIEW_STATUSES = (
    REVIEW_STATUS_PENDING,
    REVIEW_STATUS_CONFIRMED,
    REVIEW_STATUS_REJECTED,
)


class DocumentReviewQueue(Base, TimestampMixin):
    """AI 인식 결과가 자동확정 기준을 충족하지 못해 담당자 검토가 필요한 큐."""

    __tablename__ = "document_review_queue"

    id: Mapped[int] = mapped_column(primary_key=True)
    document_file_id: Mapped[int] = mapped_column(
        ForeignKey("document_files.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # LLM 추출 원본 JSON (AI 가 만든 값. 수정 전)
    extracted_json: Mapped[dict[str, Any]] = mapped_column(JSON, nullable=False)
    review_status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=REVIEW_STATUS_PENDING, server_default=REVIEW_STATUS_PENDING, index=True
    )
    # 확인필요 사유 (rule engine 이 만든 reason list 를 join 한 문자열)
    review_reason: Mapped[str | None] = mapped_column(Text, nullable=True)
    confirmed_by: Mapped[str | None] = mapped_column(String(128), nullable=True)
    confirmed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # 담당자가 수정한 값 (원본 extracted_json 은 그대로 보존). 확정 시 이 값이 등록에 사용된다.
    corrected_json: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)

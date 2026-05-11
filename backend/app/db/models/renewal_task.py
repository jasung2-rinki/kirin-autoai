from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import Date, DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.models._mixins import TimestampMixin


RENEWAL_STATUS_PENDING = "pending"
RENEWAL_STATUS_PREPARING = "preparing"
RENEWAL_STATUS_SUBMITTED = "submitted"
RENEWAL_STATUS_COMPLETED = "completed"
RENEWAL_STATUS_ON_HOLD = "on_hold"

ALL_RENEWAL_STATUSES = (
    RENEWAL_STATUS_PENDING,
    RENEWAL_STATUS_PREPARING,
    RENEWAL_STATUS_SUBMITTED,
    RENEWAL_STATUS_COMPLETED,
    RENEWAL_STATUS_ON_HOLD,
)


class RenewalTask(Base, TimestampMixin):
    """장기 인증형 문서의 갱신업무."""

    __tablename__ = "renewal_tasks"

    id: Mapped[int] = mapped_column(primary_key=True)
    certification_document_id: Mapped[int] = mapped_column(
        ForeignKey("certification_documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    company_id: Mapped[int] = mapped_column(
        ForeignKey("companies.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    document_type_id: Mapped[int] = mapped_column(
        ForeignKey("document_types.id", ondelete="RESTRICT"), nullable=False
    )
    title: Mapped[str] = mapped_column(String(256), nullable=False)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default=RENEWAL_STATUS_PENDING, server_default=RENEWAL_STATUS_PENDING, index=True
    )
    start_date: Mapped[date] = mapped_column(Date, nullable=False)
    due_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    # 새 문서 업로드로 자동 완료된 경우, 그 새 문서 ID 를 기록한다.
    completed_by_document_id: Mapped[int | None] = mapped_column(
        ForeignKey("certification_documents.id", ondelete="SET NULL"), nullable=True
    )

    # 2차 확장 자리:
    # TODO(2차): assignee_user_id, checklist (JSON, 필요서류 목록)
    # TODO(3차): linked_project_id (영향받는 프로젝트)

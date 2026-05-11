from __future__ import annotations

from datetime import date, datetime

from sqlalchemy import Date, DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base
from app.db.models._mixins import TimestampMixin


ALERT_STATUS_PENDING = "pending"
ALERT_STATUS_SENT = "sent"
ALERT_STATUS_SKIPPED = "skipped"

ALL_ALERT_STATUSES = (ALERT_STATUS_PENDING, ALERT_STATUS_SENT, ALERT_STATUS_SKIPPED)

# 알림 시점 (설계서 7장). system_rules 또는 document_types 로 override 가능하게 설계.
ALERT_TYPE_90_DAYS = "T-90"
ALERT_TYPE_60_DAYS = "T-60"
ALERT_TYPE_30_DAYS = "T-30"
ALERT_TYPE_14_DAYS = "T-14"
ALERT_TYPE_ON_DAY = "T-0"


class ExpiryAlert(Base, TimestampMixin):
    """만료 알림 (장기 인증형 문서). 단기 제출서류형은 보통 알림 대신 제출 시점 최신본 검사로 처리."""

    __tablename__ = "expiry_alerts"

    id: Mapped[int] = mapped_column(primary_key=True)
    certification_document_id: Mapped[int] = mapped_column(
        ForeignKey("certification_documents.id", ondelete="CASCADE"), nullable=False, index=True
    )
    # T-90 / T-60 / T-30 / T-14 / T-0
    alert_type: Mapped[str] = mapped_column(String(16), nullable=False)
    alert_date: Mapped[date] = mapped_column(Date, nullable=False, index=True)
    sent_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(
        String(16), nullable=False, default=ALERT_STATUS_PENDING, server_default=ALERT_STATUS_PENDING, index=True
    )

    # 2차 확장 자리:
    # TODO(2차): channel (email/slack/kakao), recipient_user_id, payload (JSON)

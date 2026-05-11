from __future__ import annotations

from typing import Any

from sqlalchemy import JSON, Boolean, String, Text
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import expression

from app.db.base import Base
from app.db.models._mixins import TimestampMixin


class SystemRule(Base, TimestampMixin):
    """변경 가능한 시스템 룰 (알림 오프셋, 자동확정 임계치 override 등).

    예시 key/value:
      - "alert_offsets": [90, 60, 30, 14, 0]
      - "auto_confirm_min_confidence_override": 0.93
      - "company_name_match_threshold": 0.85
    """

    __tablename__ = "system_rules"

    id: Mapped[int] = mapped_column(primary_key=True)
    rule_key: Mapped[str] = mapped_column(String(128), nullable=False, unique=True, index=True)
    rule_value: Mapped[dict[str, Any] | list | str | int | float | bool | None] = mapped_column(
        JSON, nullable=True
    )
    description: Mapped[str | None] = mapped_column(Text, nullable=True)
    active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=expression.true()
    )

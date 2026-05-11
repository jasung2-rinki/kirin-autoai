from __future__ import annotations

from sqlalchemy import JSON, Boolean, String
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import expression

from app.db.base import Base
from app.db.models._mixins import TimestampMixin


class Company(Base, TimestampMixin):
    """회사 마스터. aliases 는 회사명 별칭 매칭에 사용된다."""

    __tablename__ = "companies"

    id: Mapped[int] = mapped_column(primary_key=True)
    canonical_name: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    business_number: Mapped[str | None] = mapped_column(String(32), nullable=True, index=True)
    # 예: ["주식회사 기린", "㈜기린", "기린", "KIRIN"]
    aliases: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)
    active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=expression.true()
    )

    # 2차 확장 자리: 담당자 매핑, 부서, 외부 시스템 ID 등.
    # TODO(2차): assignee_user_id, department, external_keys (JSON)

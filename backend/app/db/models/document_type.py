from __future__ import annotations

from sqlalchemy import JSON, Boolean, Integer, String
from sqlalchemy.orm import Mapped, mapped_column
from sqlalchemy.sql import expression

from app.db.base import Base
from app.db.models._mixins import TimestampMixin


class DocumentType(Base, TimestampMixin):
    """문서유형 설정. 키워드, 필수필드, 갱신 기준은 모두 여기서 수정 가능하다."""

    __tablename__ = "document_types"

    id: Mapped[int] = mapped_column(primary_key=True)
    code: Mapped[str] = mapped_column(String(64), nullable=False, unique=True, index=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    # 장기인증 / 단기증명 / 시험자료(2차) / 제품인증(2차) ...
    category: Mapped[str] = mapped_column(String(32), nullable=False)
    is_long_term_certification: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=False, server_default=expression.false()
    )
    # 단기 제출서류의 기본 유효기간 (만료일이 문서에 명시 안 됐을 때 fallback)
    default_validity_days: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # 만료 며칠 전 갱신업무 생성할지 (장기 인증형만 의미 있음)
    renewal_start_days_before_expiry: Mapped[int | None] = mapped_column(Integer, nullable=True)
    # JSON 배열: ["company_name", "business_number", "issue_date", "expiry_date"]
    required_fields: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    # JSON 배열: 문서 인식용 키워드
    keywords: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=expression.true()
    )

    # 2차 확장 자리: 문서별 커스텀 추출 프롬프트, 알림 채널, 담당자 매핑 등.
    # TODO(2차): extraction_prompt_override, alert_offsets_override (JSON), assignee_user_id

from __future__ import annotations

from datetime import date, datetime

from typing import TYPE_CHECKING

from sqlalchemy import Boolean, Date, DateTime, ForeignKey, Index, String
from sqlalchemy.orm import Mapped, mapped_column, relationship
from sqlalchemy.sql import expression

from app.db.base import Base
from app.db.models._mixins import TimestampMixin

if TYPE_CHECKING:
    from app.db.models.company import Company
    from app.db.models.document_type import DocumentType


# 인증·서류 상태 (설계서 10장)
DOC_STATUS_ACTIVE = "active"
DOC_STATUS_EXPIRING_SOON = "expiring_soon"
DOC_STATUS_EXPIRED = "expired"
DOC_STATUS_ARCHIVED = "archived"

ALL_DOC_STATUSES = (
    DOC_STATUS_ACTIVE,
    DOC_STATUS_EXPIRING_SOON,
    DOC_STATUS_EXPIRED,
    DOC_STATUS_ARCHIVED,
)


class CertificationDocument(Base, TimestampMixin):
    """확정 등록된 인증·서류 관리대장."""

    __tablename__ = "certification_documents"

    id: Mapped[int] = mapped_column(primary_key=True)
    company_id: Mapped[int] = mapped_column(
        ForeignKey("companies.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    document_type_id: Mapped[int] = mapped_column(
        ForeignKey("document_types.id", ondelete="RESTRICT"), nullable=False, index=True
    )
    document_file_id: Mapped[int] = mapped_column(
        ForeignKey("document_files.id", ondelete="RESTRICT"), nullable=False
    )

    document_name: Mapped[str] = mapped_column(String(256), nullable=False)
    company_name_extracted: Mapped[str | None] = mapped_column(String(255), nullable=True)
    business_number_extracted: Mapped[str | None] = mapped_column(String(32), nullable=True)
    issue_date: Mapped[date | None] = mapped_column(Date, nullable=True)
    expiry_date: Mapped[date | None] = mapped_column(Date, nullable=True, index=True)
    certificate_number: Mapped[str | None] = mapped_column(String(128), nullable=True)
    issuer: Mapped[str | None] = mapped_column(String(255), nullable=True)
    # 1차 MVP 에서는 product_item 을 단일 문자열로 보관. 2차 확장에서 별도 테이블로 정규화 예정.
    product_item: Mapped[str | None] = mapped_column(String(256), nullable=True)

    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default=DOC_STATUS_ACTIVE, server_default=DOC_STATUS_ACTIVE, index=True
    )
    is_latest: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default=expression.true(), index=True
    )
    archived_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # 관계 — JOIN 없이도 expiry/renewal 서비스가 doc_type 메타데이터에 접근할 수 있게.
    company: Mapped["Company"] = relationship(lazy="joined")
    document_type: Mapped["DocumentType"] = relationship(lazy="joined")

    __table_args__ = (
        # 최신본 조회 가속 — 같은 회사+문서종류+품목 의 active 문서 검색에 사용.
        Index(
            "ix_cert_doc_latest_lookup",
            "company_id",
            "document_type_id",
            "product_item",
            "is_latest",
        ),
    )

    # 2차 확장 자리:
    # TODO(2차): product_id, model_id, test_item (시험성적서/KC 등 품목·모델·시험항목 기준 관리)
    # TODO(3차): linked_project_ids, linked_contract_ids (조달/계약 연계)

"""Certification Document Registry API (인증·서류 관리대장 화면 #3)."""
from __future__ import annotations

from datetime import date, datetime

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models.certification_document import (
    ALL_DOC_STATUSES,
    CertificationDocument,
)
from app.db.session import get_db

router = APIRouter(prefix="/registry", tags=["registry"])


class CertificationDocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    company_id: int
    document_type_id: int
    document_file_id: int
    document_name: str
    company_name_extracted: str | None
    business_number_extracted: str | None
    issue_date: date | None
    expiry_date: date | None
    certificate_number: str | None
    issuer: str | None
    product_item: str | None
    status: str
    is_latest: bool
    archived_at: datetime | None
    days_until_expiry: int | None
    created_at: datetime

    @classmethod
    def from_model(cls, cd: CertificationDocument) -> "CertificationDocumentResponse":
        dte = (
            (cd.expiry_date - date.today()).days
            if cd.expiry_date is not None
            else None
        )
        return cls(
            id=cd.id,
            company_id=cd.company_id,
            document_type_id=cd.document_type_id,
            document_file_id=cd.document_file_id,
            document_name=cd.document_name,
            company_name_extracted=cd.company_name_extracted,
            business_number_extracted=cd.business_number_extracted,
            issue_date=cd.issue_date,
            expiry_date=cd.expiry_date,
            certificate_number=cd.certificate_number,
            issuer=cd.issuer,
            product_item=cd.product_item,
            status=cd.status,
            is_latest=cd.is_latest,
            archived_at=cd.archived_at,
            days_until_expiry=dte,
            created_at=cd.created_at,
        )


@router.get("/documents", response_model=list[CertificationDocumentResponse])
def list_documents(
    status: str | None = Query(default=None),
    company_id: int | None = Query(default=None),
    document_type_id: int | None = Query(default=None),
    is_latest: bool | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    session: Session = Depends(get_db),
) -> list[CertificationDocumentResponse]:
    stmt = select(CertificationDocument).order_by(
        CertificationDocument.expiry_date.asc().nulls_last(),
        CertificationDocument.id.desc(),
    )
    if status is not None:
        if status not in ALL_DOC_STATUSES:
            raise HTTPException(400, f"unknown status={status!r}")
        stmt = stmt.where(CertificationDocument.status == status)
    if company_id is not None:
        stmt = stmt.where(CertificationDocument.company_id == company_id)
    if document_type_id is not None:
        stmt = stmt.where(CertificationDocument.document_type_id == document_type_id)
    if is_latest is not None:
        stmt = stmt.where(CertificationDocument.is_latest.is_(is_latest))
    rows = session.execute(stmt.limit(limit).offset(offset)).scalars().all()
    return [CertificationDocumentResponse.from_model(r) for r in rows]


@router.get("/documents/{doc_id}", response_model=CertificationDocumentResponse)
def get_document(doc_id: int, session: Session = Depends(get_db)) -> CertificationDocumentResponse:
    cd = session.get(CertificationDocument, doc_id)
    if cd is None:
        raise HTTPException(404, "certification_document not found")
    return CertificationDocumentResponse.from_model(cd)

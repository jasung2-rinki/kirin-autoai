"""Expiry API + admin sweep.

GET /expiry/alerts        — 알림 row 목록 (status / type / within_days 필터).
GET /expiry/upcoming      — 만료 N일 이내의 certification_documents 목록.
POST /admin/sweep         — expiry + renewal sweep 동시 실행. 결과 요약 반환.
"""
from __future__ import annotations

from datetime import date, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.db.models.certification_document import CertificationDocument
from app.db.models.expiry_alert import ALL_ALERT_STATUSES, ExpiryAlert
from app.db.session import get_db
from app.services import expiry_service, renewal_service

router = APIRouter(tags=["expiry"])


class ExpiryAlertResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    certification_document_id: int
    alert_type: str
    alert_date: date
    status: str
    sent_at: datetime | None
    created_at: datetime


class UpcomingDocResponse(BaseModel):
    id: int
    document_name: str
    company_id: int
    company_name_extracted: str | None
    expiry_date: date
    days_until_expiry: int
    status: str


@router.get("/expiry/alerts", response_model=list[ExpiryAlertResponse])
def list_alerts(
    status: str | None = Query(default=None),
    alert_type: str | None = Query(default=None),
    within_days: int | None = Query(
        default=None, ge=0,
        description="alert_date 가 today 이후 N일 이내인 row 만",
    ),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    session: Session = Depends(get_db),
) -> list[ExpiryAlertResponse]:
    stmt = select(ExpiryAlert).order_by(ExpiryAlert.alert_date.asc())
    if status is not None:
        if status not in ALL_ALERT_STATUSES:
            raise HTTPException(400, f"unknown status={status!r}")
        stmt = stmt.where(ExpiryAlert.status == status)
    if alert_type is not None:
        stmt = stmt.where(ExpiryAlert.alert_type == alert_type)
    if within_days is not None:
        today = date.today()
        stmt = stmt.where(
            ExpiryAlert.alert_date >= today,
            ExpiryAlert.alert_date <= today + timedelta(days=within_days),
        )
    rows = session.execute(stmt.limit(limit).offset(offset)).scalars().all()
    return [ExpiryAlertResponse.model_validate(r) for r in rows]


@router.get("/expiry/upcoming", response_model=list[UpcomingDocResponse])
def list_upcoming(
    within_days: int = Query(default=90, ge=0, le=365),
    session: Session = Depends(get_db),
) -> list[UpcomingDocResponse]:
    """is_latest=True 이면서 today <= expiry_date <= today+within_days 인 문서들."""
    today = date.today()
    cutoff = today + timedelta(days=within_days)
    stmt = (
        select(CertificationDocument)
        .where(
            CertificationDocument.is_latest.is_(True),
            CertificationDocument.expiry_date.is_not(None),
            CertificationDocument.expiry_date >= today,
            CertificationDocument.expiry_date <= cutoff,
        )
        .order_by(CertificationDocument.expiry_date.asc())
    )
    rows = session.execute(stmt).scalars().all()
    return [
        UpcomingDocResponse(
            id=r.id,
            document_name=r.document_name,
            company_id=r.company_id,
            company_name_extracted=r.company_name_extracted,
            expiry_date=r.expiry_date,
            days_until_expiry=(r.expiry_date - today).days,
            status=r.status,
        )
        for r in rows
    ]


@router.post("/admin/sweep")
def admin_sweep(session: Session = Depends(get_db)) -> dict[str, Any]:
    """expiry status 재계산 + 누락 알림 보강 + 갱신업무 추가 생성."""
    expiry_summary = expiry_service.sweep_all(session)
    renewal_summary = renewal_service.sweep_all(session)
    return {
        "expiry": {
            "documents_scanned": expiry_summary.documents_scanned,
            "status_changes": expiry_summary.status_changes,
            "alerts_created": expiry_summary.alerts_created,
        },
        "renewal": {
            "documents_scanned": renewal_summary.documents_scanned,
            "tasks_created": renewal_summary.tasks_created,
        },
    }

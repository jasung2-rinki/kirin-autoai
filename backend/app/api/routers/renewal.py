"""Renewal Tasks API (갱신 업무 화면 #5).

GET  /renewal/tasks                    — 목록 (status 필터).
GET  /renewal/tasks/{id}               — 상세.
POST /renewal/tasks/{id}/complete      — 수동 완료 (새 인증서 미도착 등 예외 케이스용).
                                         설계서 흐름: 새 cert 자동 등록 시 자동 완료가 기본.
"""
from __future__ import annotations

from datetime import date, datetime, timezone

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit_log import audit
from app.db.models.renewal_task import (
    ALL_RENEWAL_STATUSES,
    RENEWAL_STATUS_COMPLETED,
    RenewalTask,
)
from app.db.session import get_db

router = APIRouter(prefix="/renewal", tags=["renewal"])


class RenewalTaskResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    certification_document_id: int
    company_id: int
    document_type_id: int
    title: str
    status: str
    start_date: date
    due_date: date | None
    completed_at: datetime | None
    completed_by_document_id: int | None
    created_at: datetime


class CompleteRequest(BaseModel):
    completed_by_document_id: int | None = None
    note: str | None = None


@router.get("/tasks", response_model=list[RenewalTaskResponse])
def list_tasks(
    status: str | None = Query(default=None),
    company_id: int | None = Query(default=None),
    limit: int = Query(default=100, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    session: Session = Depends(get_db),
) -> list[RenewalTaskResponse]:
    stmt = select(RenewalTask).order_by(
        RenewalTask.due_date.asc().nulls_last(), RenewalTask.id.desc()
    )
    if status is not None:
        if status not in ALL_RENEWAL_STATUSES:
            raise HTTPException(400, f"unknown status={status!r}")
        stmt = stmt.where(RenewalTask.status == status)
    if company_id is not None:
        stmt = stmt.where(RenewalTask.company_id == company_id)
    rows = session.execute(stmt.limit(limit).offset(offset)).scalars().all()
    return [RenewalTaskResponse.model_validate(r) for r in rows]


@router.get("/tasks/{task_id}", response_model=RenewalTaskResponse)
def get_task(task_id: int, session: Session = Depends(get_db)) -> RenewalTaskResponse:
    t = session.get(RenewalTask, task_id)
    if t is None:
        raise HTTPException(404, "renewal_task not found")
    return RenewalTaskResponse.model_validate(t)


@router.post("/tasks/{task_id}/complete", response_model=RenewalTaskResponse)
def complete_task(
    task_id: int,
    body: CompleteRequest,
    session: Session = Depends(get_db),
) -> RenewalTaskResponse:
    t = session.get(RenewalTask, task_id)
    if t is None:
        raise HTTPException(404, "renewal_task not found")
    if t.status == RENEWAL_STATUS_COMPLETED:
        raise HTTPException(409, "already completed")

    prev = t.status
    t.status = RENEWAL_STATUS_COMPLETED
    t.completed_at = datetime.now(tz=timezone.utc)
    if body.completed_by_document_id is not None:
        t.completed_by_document_id = body.completed_by_document_id
    session.commit()
    audit(
        "renewal_task.completed",
        id=t.id,
        before=prev,
        completed_by_document_id=t.completed_by_document_id,
        note=body.note,
        manual=True,
    )
    return RenewalTaskResponse.model_validate(t)

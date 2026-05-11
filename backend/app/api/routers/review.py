"""Review Queue API.

GET  /review/queue              — pending 검토 목록.
GET  /review/queue/{id}         — 상세 (extracted_json + ocr_text 발췌 + 사유 + 원본 메타).
POST /review/queue/{id}/confirm — corrected_json (있으면) 또는 extracted_json 으로 등록.
                                  company_id 또는 rule_engine.match_company 로 회사 해석.
POST /review/queue/{id}/reject  — 반려. document_file 은 그대로 두고 review_queue 만 상태 전이.
"""
from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, ConfigDict
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit_log import audit
from app.db.models.company import Company
from app.db.models.document_file import DocumentFile, FILE_STATUS_CONFIRMED
from app.db.models.document_type import DocumentType
from app.db.models.review_queue import (
    ALL_REVIEW_STATUSES,
    DocumentReviewQueue,
    REVIEW_STATUS_CONFIRMED,
    REVIEW_STATUS_PENDING,
    REVIEW_STATUS_REJECTED,
)
from app.db.session import get_db
from app.schemas.extraction import ExtractionResult
from app.services import registry_service, rule_engine
from app.services.rule_engine import RuleEngineDecision

router = APIRouter(prefix="/review", tags=["review"])


class ReviewQueueSummary(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: int
    document_file_id: int
    review_status: str
    review_reason: str | None
    confirmed_by: str | None
    confirmed_at: datetime | None
    created_at: datetime
    updated_at: datetime


class ReviewQueueDetail(ReviewQueueSummary):
    extracted_json: dict[str, Any]
    corrected_json: dict[str, Any] | None
    ocr_text_excerpt: str | None
    original_filename: str | None
    file_sha256: str | None


class ConfirmRequest(BaseModel):
    """corrected_json 이 없으면 extracted_json 을 그대로 사용.
    company_id 가 없으면 rule_engine.match_company 로 자동 매칭 시도, 실패 시 400."""

    corrected_json: dict[str, Any] | None = None
    company_id: int | None = None
    confirmed_by: str | None = None


class RejectRequest(BaseModel):
    confirmed_by: str | None = None
    reason: str | None = None


@router.get("/queue", response_model=list[ReviewQueueSummary])
def list_review_queue(
    review_status: str | None = Query(default=REVIEW_STATUS_PENDING),
    limit: int = Query(default=50, ge=1, le=500),
    offset: int = Query(default=0, ge=0),
    session: Session = Depends(get_db),
) -> list[ReviewQueueSummary]:
    stmt = select(DocumentReviewQueue).order_by(DocumentReviewQueue.id.desc())
    if review_status is not None:
        if review_status not in ALL_REVIEW_STATUSES:
            raise HTTPException(400, f"unknown review_status={review_status!r}")
        stmt = stmt.where(DocumentReviewQueue.review_status == review_status)
    rows = session.execute(stmt.limit(limit).offset(offset)).scalars().all()
    return [ReviewQueueSummary.model_validate(r) for r in rows]


@router.get("/queue/{review_id}", response_model=ReviewQueueDetail)
def get_review_item(review_id: int, session: Session = Depends(get_db)) -> ReviewQueueDetail:
    rq = session.get(DocumentReviewQueue, review_id)
    if rq is None:
        raise HTTPException(404, "review item not found")
    df = session.get(DocumentFile, rq.document_file_id)
    excerpt = None
    if df and df.ocr_text:
        excerpt = df.ocr_text[:1500] + ("\n...(truncated)" if len(df.ocr_text) > 1500 else "")
    return ReviewQueueDetail(
        id=rq.id,
        document_file_id=rq.document_file_id,
        review_status=rq.review_status,
        review_reason=rq.review_reason,
        confirmed_by=rq.confirmed_by,
        confirmed_at=rq.confirmed_at,
        created_at=rq.created_at,
        updated_at=rq.updated_at,
        extracted_json=rq.extracted_json,
        corrected_json=rq.corrected_json,
        ocr_text_excerpt=excerpt,
        original_filename=df.original_filename if df else None,
        file_sha256=df.file_sha256 if df else None,
    )


@router.post("/queue/{review_id}/confirm")
def confirm_review_item(
    review_id: int,
    body: ConfirmRequest,
    session: Session = Depends(get_db),
) -> dict[str, Any]:
    rq = session.get(DocumentReviewQueue, review_id)
    if rq is None:
        raise HTTPException(404, "review item not found")
    if rq.review_status != REVIEW_STATUS_PENDING:
        raise HTTPException(
            409, f"review item already {rq.review_status!r}"
        )

    df = session.get(DocumentFile, rq.document_file_id)
    if df is None:
        raise HTTPException(404, "document_file not found")

    data = body.corrected_json or rq.extracted_json
    try:
        extraction = ExtractionResult.model_validate(data)
    except Exception as exc:  # noqa: BLE001
        raise HTTPException(400, f"extraction payload invalid: {exc}") from exc

    # document_type
    dt = None
    if extraction.document_type_code:
        dt = session.execute(
            select(DocumentType).where(
                DocumentType.code == extraction.document_type_code,
                DocumentType.active.is_(True),
            )
        ).scalar_one_or_none()
    if dt is None:
        raise HTTPException(
            400, f"document_type_code={extraction.document_type_code!r} 가 활성 후보에 없음"
        )

    # company
    company = None
    if body.company_id is not None:
        company = session.get(Company, body.company_id)
        if company is None or not company.active:
            raise HTTPException(400, f"company id={body.company_id} 없음 또는 비활성")
    else:
        company = rule_engine.match_company(session, extraction)
        if company is None:
            raise HTTPException(
                400,
                "회사 매칭 실패 — company_id 를 body 에 명시하거나 companies 에 별칭/사업자번호 추가 필요",
            )

    issue_d = rule_engine.parse_iso_date(extraction.issue_date)
    expiry_d = rule_engine.parse_iso_date(extraction.expiry_date)

    decision = RuleEngineDecision(
        auto_confirm=True,
        reasons=[],
        company=company,
        document_type=dt,
        issue_date=issue_d,
        expiry_date=expiry_d,
    )

    cert_doc = registry_service.register_confirmed(
        session, df=df, extraction=extraction, decision=decision
    )

    rq.review_status = REVIEW_STATUS_CONFIRMED
    rq.confirmed_at = datetime.now(tz=timezone.utc)
    rq.confirmed_by = body.confirmed_by or "admin"
    rq.corrected_json = body.corrected_json  # 담당자 수정값 보존 (없으면 None 그대로)
    df.upload_status = FILE_STATUS_CONFIRMED
    session.commit()
    audit(
        "review_queue.confirmed",
        id=rq.id, cert_doc_id=cert_doc.id, confirmed_by=rq.confirmed_by,
    )
    return {
        "review_id": rq.id,
        "review_status": rq.review_status,
        "certification_document_id": cert_doc.id,
    }


@router.post("/queue/{review_id}/reject")
def reject_review_item(
    review_id: int,
    body: RejectRequest,
    session: Session = Depends(get_db),
) -> dict[str, Any]:
    rq = session.get(DocumentReviewQueue, review_id)
    if rq is None:
        raise HTTPException(404, "review item not found")
    if rq.review_status != REVIEW_STATUS_PENDING:
        raise HTTPException(409, f"review item already {rq.review_status!r}")

    rq.review_status = REVIEW_STATUS_REJECTED
    rq.confirmed_at = datetime.now(tz=timezone.utc)
    rq.confirmed_by = body.confirmed_by or "admin"
    if body.reason:
        rq.review_reason = (
            f"{rq.review_reason or ''}\n[REJECTED] {body.reason}"
        ).strip()
    session.commit()
    audit("review_queue.rejected", id=rq.id, confirmed_by=rq.confirmed_by)
    return {"review_id": rq.id, "review_status": rq.review_status}

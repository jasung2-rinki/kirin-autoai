"""Renewal task generation + auto-completion on replacement.

설계서 7장 (Renewal Task Module) + 11장 (새 문서 등록 시 갱신업무 자동 완료).

규칙:
- 장기 인증형 문서만 대상. document_types.renewal_start_days_before_expiry 가 None 이면
  생성하지 않는다.
- start_date = expiry_date - renewal_start_days_before_expiry.
- 오늘 >= start_date 이면 즉시 생성. 아직이면 생성하지 않고 다음 sweep 이 다룬다.
- idempotency: 같은 certification_document_id 에 대해 status not in (completed, on_hold)
  인 task 가 이미 있으면 새로 만들지 않는다.

새 인증서가 등록되어 기존이 archived 되면, 기존의 pending renewal_tasks 를
``completed_by_document_id = new_doc.id`` 로 completed 처리한다.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit_log import audit
from app.db.models.certification_document import CertificationDocument
from app.db.models.renewal_task import (
    ALL_RENEWAL_STATUSES,
    RENEWAL_STATUS_COMPLETED,
    RENEWAL_STATUS_ON_HOLD,
    RENEWAL_STATUS_PENDING,
    RenewalTask,
)

logger = logging.getLogger(__name__)


_OPEN_STATUSES = {
    s for s in ALL_RENEWAL_STATUSES
    if s not in {RENEWAL_STATUS_COMPLETED, RENEWAL_STATUS_ON_HOLD}
}


@dataclass
class RenewalSweepSummary:
    documents_scanned: int = 0
    tasks_created: int = 0


def _renewal_start_date(cert_doc: CertificationDocument) -> date | None:
    dt = cert_doc.document_type
    if dt is None or not dt.is_long_term_certification:
        return None
    if cert_doc.expiry_date is None or dt.renewal_start_days_before_expiry is None:
        return None
    return cert_doc.expiry_date - timedelta(days=dt.renewal_start_days_before_expiry)


def _has_open_task(session: Session, cert_doc_id: int) -> bool:
    row = session.execute(
        select(RenewalTask.id).where(
            RenewalTask.certification_document_id == cert_doc_id,
            RenewalTask.status.in_(_OPEN_STATUSES),
        ).limit(1)
    ).scalar_one_or_none()
    return row is not None


def generate_for(
    session: Session,
    cert_doc: CertificationDocument,
    *,
    today: date | None = None,
) -> RenewalTask | None:
    """장기 인증형이고 오늘이 갱신 시작일 이후이면 task 를 생성한다. idempotent."""
    start = _renewal_start_date(cert_doc)
    if start is None:
        return None
    today = today or date.today()
    if today < start:
        return None
    if _has_open_task(session, cert_doc.id):
        return None

    company_name = cert_doc.company_name_extracted or "(unknown)"
    title = f"{company_name} {cert_doc.document_name} 갱신"
    task = RenewalTask(
        certification_document_id=cert_doc.id,
        company_id=cert_doc.company_id,
        document_type_id=cert_doc.document_type_id,
        title=title,
        status=RENEWAL_STATUS_PENDING,
        start_date=start,
        due_date=cert_doc.expiry_date,
    )
    session.add(task)
    session.flush()
    audit(
        "renewal_task.created",
        id=task.id,
        cert_doc_id=cert_doc.id,
        start_date=str(start),
        due_date=str(cert_doc.expiry_date),
    )
    return task


def complete_for_replacement(
    session: Session,
    *,
    archived_doc: CertificationDocument,
    new_doc: CertificationDocument,
) -> int:
    """archived_doc 의 open renewal_tasks 를 completed 처리. 반환: 처리된 task 수."""
    open_tasks = (
        session.execute(
            select(RenewalTask).where(
                RenewalTask.certification_document_id == archived_doc.id,
                RenewalTask.status.in_(_OPEN_STATUSES),
            )
        )
        .scalars()
        .all()
    )
    completed_at = datetime.now(tz=timezone.utc)
    for t in open_tasks:
        prev = t.status
        t.status = RENEWAL_STATUS_COMPLETED
        t.completed_at = completed_at
        t.completed_by_document_id = new_doc.id
        audit(
            "renewal_task.completed",
            id=t.id,
            before=prev,
            replaced_by_cert_doc=new_doc.id,
        )
    if open_tasks:
        session.flush()
    return len(open_tasks)


def sweep_all(session: Session, *, today: date | None = None) -> RenewalSweepSummary:
    """모든 is_latest 문서에 대해 갱신업무 생성 기회를 다시 검토. idempotent."""
    summary = RenewalSweepSummary()
    rows = (
        session.execute(
            select(CertificationDocument).where(
                CertificationDocument.is_latest.is_(True),
            )
        )
        .scalars()
        .all()
    )
    for doc in rows:
        summary.documents_scanned += 1
        task = generate_for(session, doc, today=today)
        if task is not None:
            summary.tasks_created += 1
    session.commit()
    return summary

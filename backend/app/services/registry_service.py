"""Certification Document Registry — 자동확정된 문서의 관리대장 등록과 archived 처리.

설계서 6 (자동확정), 10 (상태 변경), 11 (새 문서 등록 시 기존 문서 교체) 의 규칙을 구현.

상태 계산 (설계서 10장):
- 만료일 없음 → active 로 두되 needs_review 가 보통 먼저 잡아냄.
- 오늘 < 만료일 - 30 → active
- 만료일 - 30 <= 오늘 < 만료일 → expiring_soon
- 오늘 >= 만료일 → expired

최신본 판정 (설계서 11장):
- 동일 (company_id, document_type_id, product_item) 의 기존 is_latest 문서와 비교.
- 새 문서 issue_date > 기존 OR 새 문서 expiry_date > 기존 → 기존을 archived.
- 모두 비교해도 새 문서가 어느 기존보다 더 새로운 게 없으면 새 문서는 is_latest=False.
"""
from __future__ import annotations

import logging
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit_log import audit
from app.db.models.certification_document import (
    CertificationDocument,
    DOC_STATUS_ACTIVE,
    DOC_STATUS_ARCHIVED,
    DOC_STATUS_EXPIRED,
    DOC_STATUS_EXPIRING_SOON,
)
from app.db.models.document_file import DocumentFile
from app.db.models.review_queue import DocumentReviewQueue, REVIEW_STATUS_PENDING
from app.schemas.extraction import ExtractionResult
from app.services.rule_engine import RuleEngineDecision

logger = logging.getLogger(__name__)


# ----- status 계산 -----


def compute_status(expiry_d: date | None, *, today: date | None = None) -> str:
    today = today or date.today()
    if expiry_d is None:
        return DOC_STATUS_ACTIVE
    if today >= expiry_d:
        return DOC_STATUS_EXPIRED
    if today >= (expiry_d - timedelta(days=30)):
        return DOC_STATUS_EXPIRING_SOON
    return DOC_STATUS_ACTIVE


# ----- 자동확정 등록 -----


def register_confirmed(
    session: Session,
    *,
    df: DocumentFile,
    extraction: ExtractionResult,
    decision: RuleEngineDecision,
) -> CertificationDocument:
    """auto_confirm == True 인 경우만 호출. CertificationDocument 를 생성하고
    기존 동일 (회사, 문서종류, 품목) 의 is_latest 문서를 archived 처리한다.
    """
    assert decision.auto_confirm, "register_confirmed called for non-auto-confirm decision"
    assert decision.company is not None and decision.document_type is not None

    product_item = (extraction.product_item or "").strip() or None
    new_status = compute_status(decision.expiry_date)

    new_doc = CertificationDocument(
        company_id=decision.company.id,
        document_type_id=decision.document_type.id,
        document_file_id=df.id,
        document_name=decision.document_type.name,
        company_name_extracted=extraction.company_name,
        business_number_extracted=extraction.business_number,
        issue_date=decision.issue_date,
        expiry_date=decision.expiry_date,
        certificate_number=extraction.certificate_number,
        issuer=extraction.issuer,
        product_item=product_item,
        status=new_status,
        is_latest=True,
    )
    session.add(new_doc)
    session.flush()  # id 확보

    archived_count, demoted = _archive_old_versions(session, new_doc)
    if demoted:
        # 기존 중 더 최신인 row 가 남아 있다면 새 row 를 latest 가 아니도록 강등.
        new_doc.is_latest = False

    session.commit()
    audit(
        "certification_document.created",
        id=new_doc.id,
        company_id=new_doc.company_id,
        document_type_id=new_doc.document_type_id,
        product_item=new_doc.product_item,
        is_latest=new_doc.is_latest,
        status=new_doc.status,
        archived_count=archived_count,
    )

    # 만료알림 + 갱신업무 자동 생성. 순환 import 방지를 위해 지연 import.
    # 새 row 가 is_latest=False (demoted) 면 알림/업무 생성을 건너뛴다.
    if new_doc.is_latest:
        from app.services import expiry_service, renewal_service

        expiry_service.generate_alerts_for(session, new_doc)
        renewal_service.generate_for(session, new_doc)
        session.commit()

    return new_doc


def _archive_old_versions(
    session: Session, new_doc: CertificationDocument
) -> tuple[int, bool]:
    """반환: (archived_count, demoted).

    - archived_count: 새 문서로 교체되어 archived 된 기존 row 수.
    - demoted: 기존 중 새 문서보다 더 최신인 게 남아 있어 새 문서가 is_latest=False 되어야 하는지.
    """
    stmt = select(CertificationDocument).where(
        CertificationDocument.id != new_doc.id,
        CertificationDocument.company_id == new_doc.company_id,
        CertificationDocument.document_type_id == new_doc.document_type_id,
        CertificationDocument.is_latest.is_(True),
    )
    # product_item NULL == NULL 매칭 (동일 그룹으로 취급)
    if new_doc.product_item is None:
        stmt = stmt.where(CertificationDocument.product_item.is_(None))
    else:
        stmt = stmt.where(CertificationDocument.product_item == new_doc.product_item)

    existing = session.execute(stmt).scalars().all()
    archived_count = 0
    has_newer_existing = False
    now = datetime.now(tz=timezone.utc)

    # 지연 import: archive 발생 시 기존 row 의 open renewal_tasks 를 자동 완료.
    from app.services import renewal_service

    for old in existing:
        if _is_newer_than(new_doc, old):
            old.is_latest = False
            old.status = DOC_STATUS_ARCHIVED
            old.archived_at = now
            archived_count += 1
            audit(
                "certification_document.archived",
                id=old.id,
                replaced_by=new_doc.id,
                old_issue=str(old.issue_date),
                old_expiry=str(old.expiry_date),
            )
            renewal_service.complete_for_replacement(
                session, archived_doc=old, new_doc=new_doc
            )
        else:
            has_newer_existing = True

    return archived_count, has_newer_existing


def _is_newer_than(
    new_doc: CertificationDocument, old: CertificationDocument
) -> bool:
    """설계서 11장: 새 issue_date > 기존 OR 새 expiry_date > 기존 이면 새가 더 최신."""
    new_issue = new_doc.issue_date
    new_expiry = new_doc.expiry_date
    if new_issue and old.issue_date and new_issue > old.issue_date:
        return True
    if new_expiry and old.expiry_date and new_expiry > old.expiry_date:
        return True
    return False


# ----- review queue -----


def send_to_review_queue(
    session: Session,
    *,
    df: DocumentFile,
    extraction: ExtractionResult,
    reasons: list[str],
) -> DocumentReviewQueue:
    """auto_confirm == False 또는 dedup 케이스에서 호출. review_queue row 생성."""
    rq = DocumentReviewQueue(
        document_file_id=df.id,
        extracted_json=extraction.model_dump(mode="json"),
        review_status=REVIEW_STATUS_PENDING,
        review_reason=" / ".join(reasons) if reasons else None,
    )
    session.add(rq)
    session.commit()
    audit(
        "review_queue.created",
        id=rq.id,
        document_file_id=df.id,
        reason_count=len(reasons),
    )
    return rq

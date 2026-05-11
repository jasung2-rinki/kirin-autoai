"""Expiry alert generation + status recompute.

설계서 7장 (만료 알림) + 10장 (상태 자동 변경) 의 규칙을 구현.

규칙:
- 장기 인증형 문서 (document_types.is_long_term_certification == True) 에 대해서만
  expiry_alerts row 를 만든다. 단기 제출서류형은 보통 알림 대신 제출 시점에 최신본
  검사로 처리한다 (설계 3.2).
- 알림 시점: T-90, T-60, T-30, T-14, T-0 (만료일 당일).
- alert_date 가 ``today`` 이전이면 (이미 지난 시점) 생성하지 않는다 — 과거 알림이
  pending 으로 남아 다음 sweep 에서 무의미하게 발송되는 것을 막는다.
- idempotency: (certification_document_id, alert_type) 가 이미 있으면 추가하지 않는다.

NOTE: 알림 발송 채널 (이메일/슬랙 등)은 2차 확장 자리다.
``expiry_alerts.status`` 는 row 생성 시 'pending' 으로 들어가며, 발송 로직 추가 시
sent / skipped 로 전이한다.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass
from datetime import date, timedelta

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.audit_log import audit
from app.db.models.certification_document import (
    CertificationDocument,
    DOC_STATUS_ARCHIVED,
)
from app.db.models.expiry_alert import (
    ALERT_STATUS_PENDING,
    ALERT_TYPE_14_DAYS,
    ALERT_TYPE_30_DAYS,
    ALERT_TYPE_60_DAYS,
    ALERT_TYPE_90_DAYS,
    ALERT_TYPE_ON_DAY,
    ExpiryAlert,
)
from app.services.registry_service import compute_status

logger = logging.getLogger(__name__)


# (days_before_expiry, alert_type)
_DEFAULT_OFFSETS: tuple[tuple[int, str], ...] = (
    (90, ALERT_TYPE_90_DAYS),
    (60, ALERT_TYPE_60_DAYS),
    (30, ALERT_TYPE_30_DAYS),
    (14, ALERT_TYPE_14_DAYS),
    (0, ALERT_TYPE_ON_DAY),
)


@dataclass
class ExpirySweepSummary:
    documents_scanned: int = 0
    status_changes: int = 0
    alerts_created: int = 0


def alert_dates_for(
    cert_doc: CertificationDocument, *, today: date | None = None
) -> list[tuple[str, date]]:
    """주어진 문서에 대해 (alert_type, alert_date) 리스트.

    - 단기 제출서류형은 빈 리스트.
    - 만료일 없으면 빈 리스트.
    - 이미 지난 alert_date 는 생략.
    """
    if cert_doc.expiry_date is None:
        return []
    dt = cert_doc.document_type
    if dt is None or not dt.is_long_term_certification:
        return []
    today = today or date.today()
    result: list[tuple[str, date]] = []
    for days, alert_type in _DEFAULT_OFFSETS:
        ad = cert_doc.expiry_date - timedelta(days=days)
        if ad >= today:
            result.append((alert_type, ad))
    return result


def generate_alerts_for(
    session: Session,
    cert_doc: CertificationDocument,
    *,
    today: date | None = None,
) -> int:
    """idempotent. 이미 존재하는 (cert_doc_id, alert_type) 은 건너뛴다.

    반환: 새로 생성된 row 개수.
    """
    target_dates = alert_dates_for(cert_doc, today=today)
    if not target_dates:
        return 0

    existing_types = set(
        session.execute(
            select(ExpiryAlert.alert_type).where(
                ExpiryAlert.certification_document_id == cert_doc.id
            )
        ).scalars()
    )

    created = 0
    for alert_type, alert_date in target_dates:
        if alert_type in existing_types:
            continue
        session.add(
            ExpiryAlert(
                certification_document_id=cert_doc.id,
                alert_type=alert_type,
                alert_date=alert_date,
                status=ALERT_STATUS_PENDING,
            )
        )
        created += 1
        audit(
            "expiry_alert.created",
            cert_doc_id=cert_doc.id,
            alert_type=alert_type,
            alert_date=str(alert_date),
        )
    if created:
        session.flush()
    return created


def recompute_status(
    cert_doc: CertificationDocument, *, today: date | None = None
) -> str | None:
    """archived 가 아닌 row 에 대해 status 를 expiry 기반으로 재계산. 변경된 경우 반환."""
    if cert_doc.status == DOC_STATUS_ARCHIVED:
        return None
    new_status = compute_status(cert_doc.expiry_date, today=today)
    if new_status != cert_doc.status:
        prev = cert_doc.status
        cert_doc.status = new_status
        audit(
            "certification_document.status",
            id=cert_doc.id, before=prev, after=new_status,
        )
        return new_status
    return None


def sweep_all(session: Session, *, today: date | None = None) -> ExpirySweepSummary:
    """모든 is_latest=True CertificationDocument 를 순회.

    - 만료/임박 status 재계산.
    - 누락된 알림 row 추가.

    스케줄러/admin sweep 엔드포인트에서 호출. idempotent.
    """
    summary = ExpirySweepSummary()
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
        if recompute_status(doc, today=today) is not None:
            summary.status_changes += 1
        summary.alerts_created += generate_alerts_for(session, doc, today=today)
    session.commit()
    return summary

"""End-to-end: 6개 문서 유형의 자동확정 + 일부 needs_review 분기.

각 케이스는:
  - mock OCR 텍스트 / mock LLM 추출 결과를 주입
  - POST /uploads 후 BackgroundTask 동기 실행
  - document_files 와 부수 row (cert_doc, alerts, renewal) 검증
"""
from __future__ import annotations

import pytest

from app.db.models.certification_document import CertificationDocument
from app.db.models.document_file import DocumentFile
from app.db.models.expiry_alert import ExpiryAlert
from app.db.models.renewal_task import RenewalTask
from app.db.models.review_queue import DocumentReviewQueue
from tests.fixtures.extractions import (
    ALL_DOCUMENTS,
    DIRECT_PRODUCTION_EXTRACTION,
    TAX_PAYMENT_EXTRACTION,
)


def _upload(client, mock_ocr, mock_llm, *, ocr_text, extraction, filename="x.pdf"):
    mock_ocr._fixed = ocr_text
    mock_llm._override = extraction
    data = (f"%PDF-1.4 {filename}\n%%EOF").encode()
    resp = client.post(
        "/uploads", files={"file": (filename, data, "application/pdf")}
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


@pytest.mark.parametrize(
    "code,ocr,extraction",
    ALL_DOCUMENTS,
    ids=[t[0] for t in ALL_DOCUMENTS],
)
def test_auto_confirm_for_each_document_type(
    client, mock_ocr, mock_llm, company, session, code, ocr, extraction
):
    """1차 MVP 의 6 문서 유형 각각이 mock 추출로 자동확정 경로를 통과한다."""
    df_id = _upload(
        client, mock_ocr, mock_llm,
        ocr_text=ocr, extraction=extraction, filename=f"{code.lower()}.pdf",
    )
    detail = client.get(f"/uploads/{df_id}").json()
    assert detail["upload_status"] == "confirmed", (code, detail)

    df = session.get(DocumentFile, df_id)
    session.refresh(df)
    assert df.extraction_json["document_type_code"] == code

    # CertificationDocument 1건 생성
    docs = (
        session.query(CertificationDocument)
        .filter_by(document_file_id=df_id)
        .all()
    )
    assert len(docs) == 1
    doc = docs[0]
    assert doc.is_latest is True
    assert doc.company_id == company.id

    # 장기 인증형이면 알림 row 가 있어야 한다 (단기는 0).
    is_long_term = code in {"DIRECT_PRODUCTION_CERT", "SME_CONFIRMATION"}
    alerts = (
        session.query(ExpiryAlert).filter_by(certification_document_id=doc.id).all()
    )
    if is_long_term:
        assert len(alerts) > 0, f"{code} 장기인증인데 알림 없음"
    else:
        assert len(alerts) == 0, f"{code} 단기증명인데 알림 생성됨: {alerts}"


def test_low_confidence_goes_to_review_queue(client, mock_ocr, mock_llm, company, session):
    low = TAX_PAYMENT_EXTRACTION.model_copy(update={"confidence": 0.5})
    df_id = _upload(
        client, mock_ocr, mock_llm,
        ocr_text="납세증명서 ...", extraction=low,
    )
    detail = client.get(f"/uploads/{df_id}").json()
    assert detail["upload_status"] == "needs_review"

    rqs = (
        session.query(DocumentReviewQueue).filter_by(document_file_id=df_id).all()
    )
    assert len(rqs) == 1
    assert "confidence" in rqs[0].review_reason


def test_company_match_fail_goes_to_review_queue(client, mock_ocr, mock_llm, session):
    # company fixture 사용 안 함 → companies 비어 있음. confidence 0.95 여도 회사 매칭 실패로 거부.
    df_id = _upload(
        client, mock_ocr, mock_llm,
        ocr_text="x", extraction=DIRECT_PRODUCTION_EXTRACTION,
    )
    detail = client.get(f"/uploads/{df_id}").json()
    assert detail["upload_status"] == "needs_review"
    rq = session.query(DocumentReviewQueue).filter_by(document_file_id=df_id).one()
    assert "companies 테이블" in rq.review_reason


def test_review_confirm_creates_certification_document(
    client, mock_ocr, mock_llm, company, session
):
    low = TAX_PAYMENT_EXTRACTION.model_copy(update={"confidence": 0.5})
    df_id = _upload(client, mock_ocr, mock_llm, ocr_text="x", extraction=low)
    rq = session.query(DocumentReviewQueue).filter_by(document_file_id=df_id).one()

    # 담당자 확정
    resp = client.post(f"/review/queue/{rq.id}/confirm", json={"confirmed_by": "alice"})
    assert resp.status_code == 200, resp.text
    cd_id = resp.json()["certification_document_id"]
    cd = session.get(CertificationDocument, cd_id)
    assert cd.is_latest is True
    assert cd.company_id == company.id

    # document_file 도 confirmed 로 전이
    df = session.get(DocumentFile, df_id)
    session.refresh(df)
    assert df.upload_status == "confirmed"


def test_review_reject_marks_review_status(client, mock_ocr, mock_llm, company, session):
    low = TAX_PAYMENT_EXTRACTION.model_copy(update={"confidence": 0.5})
    df_id = _upload(client, mock_ocr, mock_llm, ocr_text="x", extraction=low)
    rq = session.query(DocumentReviewQueue).filter_by(document_file_id=df_id).one()

    resp = client.post(f"/review/queue/{rq.id}/reject", json={"reason": "잘못 인식됨"})
    assert resp.status_code == 200
    session.refresh(rq)
    assert rq.review_status == "rejected"
    assert "잘못 인식됨" in rq.review_reason


def test_long_term_cert_creates_renewal_task_when_due(client, mock_ocr, mock_llm, company, session):
    """expiry 임박 (renewal_start <= today) 한 장기인증은 즉시 renewal_task 생성."""
    from datetime import date, timedelta

    today = date.today()
    # DIRECT_PRODUCTION_CERT renewal_start = 60일. 50일 후 만료 → start = 10일 전 = today 이전.
    expiry = today + timedelta(days=50)
    issue = expiry - timedelta(days=365 * 2)
    ext = DIRECT_PRODUCTION_EXTRACTION.model_copy(update={
        "issue_date": issue.isoformat(),
        "expiry_date": expiry.isoformat(),
    })
    df_id = _upload(client, mock_ocr, mock_llm, ocr_text="x", extraction=ext)
    detail = client.get(f"/uploads/{df_id}").json()
    assert detail["upload_status"] == "confirmed"

    cd = (
        session.query(CertificationDocument)
        .filter_by(document_file_id=df_id)
        .one()
    )
    tasks = (
        session.query(RenewalTask)
        .filter_by(certification_document_id=cd.id)
        .all()
    )
    assert len(tasks) == 1
    assert tasks[0].status == "pending"


def test_admin_sweep_returns_summary(client, mock_ocr, mock_llm, company, session):
    # 미리 한 건 등록.
    df_id = _upload(
        client, mock_ocr, mock_llm,
        ocr_text="x", extraction=DIRECT_PRODUCTION_EXTRACTION,
    )
    resp = client.post("/admin/sweep")
    assert resp.status_code == 200
    body = resp.json()
    assert body["expiry"]["documents_scanned"] >= 1
    # 두 번째 호출은 idempotent
    body2 = client.post("/admin/sweep").json()
    assert body2["expiry"]["alerts_created"] == 0
    assert body2["renewal"]["tasks_created"] == 0

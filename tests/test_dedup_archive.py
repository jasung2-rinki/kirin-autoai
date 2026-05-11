"""Dedup + archive + demote 시나리오 테스트."""
from __future__ import annotations

from datetime import date

from app.db.models.certification_document import CertificationDocument
from app.db.models.document_file import DocumentFile
from app.db.models.renewal_task import RenewalTask
from app.db.models.review_queue import DocumentReviewQueue
from tests.fixtures.extractions import DIRECT_PRODUCTION_EXTRACTION


def _post(client, mock_ocr, mock_llm, *, ocr_text, extraction, data, filename="x.pdf"):
    mock_ocr._fixed = ocr_text
    mock_llm._override = extraction
    resp = client.post(
        "/uploads", files={"file": (filename, data, "application/pdf")}
    )
    assert resp.status_code == 201, resp.text
    return resp.json()["id"]


def test_dedup_reuses_stored_path_and_skips_pipeline(
    client, mock_ocr, mock_llm, company, session
):
    """동일 sha256 + extraction_json 가 이미 채워진 경우: 새 row + 같은 path + needs_review."""
    data = b"%PDF-1.4 unique-bytes\n%%EOF"
    df1 = _post(
        client, mock_ocr, mock_llm,
        ocr_text="DPC", extraction=DIRECT_PRODUCTION_EXTRACTION,
        data=data, filename="orig.pdf",
    )
    detail1 = client.get(f"/uploads/{df1}").json()
    assert detail1["upload_status"] == "confirmed"

    # 같은 bytes 재업로드 — OCR/LLM 은 호출 안 돼야 함.
    mock_ocr._fixed = ""  # 호출되면 빈 OCR → 추출 실패 → confirmed 가 못 됨
    resp = client.post(
        "/uploads", files={"file": ("dup.pdf", data, "application/pdf")}
    )
    assert resp.status_code == 201
    df2 = resp.json()["id"]
    detail2 = client.get(f"/uploads/{df2}").json()
    assert detail2["upload_status"] == "needs_review"

    # 같은 stored_path
    r1 = session.get(DocumentFile, df1)
    r2 = session.get(DocumentFile, df2)
    assert r1.stored_path == r2.stored_path
    # extraction_json 복사됨
    assert r2.extraction_json["document_type_code"] == "DIRECT_PRODUCTION_CERT"

    # review_queue 에 dedup 사유 row
    rq = session.query(DocumentReviewQueue).filter_by(document_file_id=df2).one()
    assert "동일 파일 재업로드" in rq.review_reason


def test_archive_marks_old_as_archived_and_completes_renewal_task(
    client, mock_ocr, mock_llm, company, session
):
    """새 발급일의 같은 (회사·문서종류·품목) → 기존 archived + open renewal_task 자동 완료."""
    from datetime import timedelta

    today = date.today()

    # 1. 첫 인증서 — expiry 임박 → renewal_task 즉시 생성됨.
    near_expiry = today + timedelta(days=40)
    near_issue = near_expiry - timedelta(days=730)
    ext_old = DIRECT_PRODUCTION_EXTRACTION.model_copy(update={
        "issue_date": near_issue.isoformat(),
        "expiry_date": near_expiry.isoformat(),
    })
    df_old = _post(
        client, mock_ocr, mock_llm,
        ocr_text="OLD", extraction=ext_old,
        data=b"%PDF-1.4 old\n%%EOF", filename="old.pdf",
    )
    cd_old = (
        session.query(CertificationDocument).filter_by(document_file_id=df_old).one()
    )
    rt_old = (
        session.query(RenewalTask)
        .filter_by(certification_document_id=cd_old.id)
        .one()
    )
    assert rt_old.status == "pending"

    # 2. 새 인증서 — 더 늦은 발급/만료.
    new_expiry = today + timedelta(days=365 * 2)
    new_issue = today
    ext_new = DIRECT_PRODUCTION_EXTRACTION.model_copy(update={
        "issue_date": new_issue.isoformat(),
        "expiry_date": new_expiry.isoformat(),
    })
    df_new = _post(
        client, mock_ocr, mock_llm,
        ocr_text="NEW", extraction=ext_new,
        data=b"%PDF-1.4 new\n%%EOF", filename="new.pdf",
    )
    cd_new = (
        session.query(CertificationDocument).filter_by(document_file_id=df_new).one()
    )

    session.refresh(cd_old)
    session.refresh(rt_old)
    assert cd_old.is_latest is False
    assert cd_old.status == "archived"
    assert cd_old.archived_at is not None
    assert rt_old.status == "completed"
    assert rt_old.completed_by_document_id == cd_new.id

    # 새 row 는 latest + active
    assert cd_new.is_latest is True


def test_demote_when_older_version_uploaded_after_newer(
    client, mock_ocr, mock_llm, company, session
):
    """이미 더 최신 버전이 latest 인 상태에서 옛 버전 업로드 → 새 row is_latest=False."""
    # 먼저 NEWER 버전 등록
    ext_newer = DIRECT_PRODUCTION_EXTRACTION.model_copy(update={
        "issue_date": "2027-01-01", "expiry_date": "2029-12-31",
    })
    df_newer = _post(
        client, mock_ocr, mock_llm,
        ocr_text="NEWER", extraction=ext_newer,
        data=b"%PDF-1.4 newer\n%%EOF",
    )

    # 이후 OLDER 버전 업로드
    ext_older = DIRECT_PRODUCTION_EXTRACTION.model_copy(update={
        "issue_date": "2024-01-01", "expiry_date": "2026-01-01",
    })
    df_older = _post(
        client, mock_ocr, mock_llm,
        ocr_text="OLDER", extraction=ext_older,
        data=b"%PDF-1.4 older\n%%EOF",
    )

    cd_newer = (
        session.query(CertificationDocument).filter_by(document_file_id=df_newer).one()
    )
    cd_older = (
        session.query(CertificationDocument).filter_by(document_file_id=df_older).one()
    )
    assert cd_newer.is_latest is True
    assert cd_newer.status == "active"
    # 옛 버전은 demoted + 만료(2026-01-01 < today)
    assert cd_older.is_latest is False
    assert cd_older.status == "expired"


def test_retry_on_error_reruns_pipeline(client, mock_ocr, mock_llm, company, session):
    """error 상태 row 의 retry → uploaded → 백그라운드 재처리 → 정상 상태 도달."""
    # OCR 가 예외 던지도록 강제.
    def boom(*args, **kwargs):
        raise RuntimeError("boom!")

    import app.services.extraction_service as es
    original = es.get_ocr_provider
    es.get_ocr_provider = lambda: type("X", (), {"name": "x", "extract": boom})()

    data = b"%PDF-1.4 retry\n%%EOF"
    resp = client.post(
        "/uploads", files={"file": ("r.pdf", data, "application/pdf")}
    )
    df_id = resp.json()["id"]
    detail = client.get(f"/uploads/{df_id}").json()
    assert detail["upload_status"] == "error"
    assert "boom" in detail["last_error"]

    # 정상 mock 으로 복원하고 retry
    es.get_ocr_provider = original
    mock_ocr._fixed = "DPC"
    mock_llm._override = DIRECT_PRODUCTION_EXTRACTION

    resp = client.post(f"/uploads/{df_id}/retry")
    assert resp.status_code == 202
    detail = client.get(f"/uploads/{df_id}").json()
    assert detail["upload_status"] == "confirmed"

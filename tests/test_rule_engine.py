"""Rule Engine 단위 테스트."""
from __future__ import annotations

from datetime import date

import pytest

from app.db.models.company import Company
from app.schemas.extraction import ExtractionResult
from app.services import rule_engine


# ===== normalization helpers =====


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("123-45-67890", "1234567890"),
        ("123 45 67890", "1234567890"),
        ("12345-67890", "1234567890"),
        ("", ""),
        (None, ""),
        ("abc-12345-xyz", "12345"),
    ],
)
def test_normalize_business_number(raw, expected):
    assert rule_engine.normalize_business_number(raw) == expected


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("주식회사 기린", "기린"),
        ("(주)기린", "기린"),
        ("㈜기린", "기린"),
        ("주식회사기린", "기린"),
        ("KIRIN", "kirin"),
        ("  주식회사  기린  ", "기린"),
        ("", ""),
        (None, ""),
    ],
)
def test_normalize_company_name(raw, expected):
    assert rule_engine.normalize_company_name(raw) == expected


@pytest.mark.parametrize(
    "raw,expected",
    [
        ("2026-05-01", date(2026, 5, 1)),
        ("2026-12-31", date(2026, 12, 31)),
        ("", None),
        (None, None),
        ("2026/05/01", None),  # ISO 만 허용
        ("2026.05.01", None),
        ("invalid", None),
    ],
)
def test_parse_iso_date(raw, expected):
    assert rule_engine.parse_iso_date(raw) == expected


# ===== match_company =====


def test_match_company_by_business_number_wins(session, company):
    # 회사명은 완전 다르고 사업자번호만 일치 → 매칭 성공.
    ext = ExtractionResult(
        company_name="알 수 없는 회사",
        business_number="123-45-67890",
        confidence=0.9,
    )
    m = rule_engine.match_company(session, ext)
    assert m is not None
    assert m.id == company.id


def test_match_company_by_alias(session, company):
    # business_number 비어 있고 alias 만으로 매칭.
    ext = ExtractionResult(
        company_name="㈜기린", business_number=None, confidence=0.9,
    )
    m = rule_engine.match_company(session, ext)
    assert m is not None and m.id == company.id


def test_match_company_no_match(session, company):
    ext = ExtractionResult(
        company_name="다른 회사", business_number="999-99-99999", confidence=0.9,
    )
    assert rule_engine.match_company(session, ext) is None


def test_match_company_skips_inactive(session):
    session.add(Company(
        canonical_name="비활성 회사",
        business_number="123-45-67890",
        aliases=[],
        active=False,
    ))
    session.commit()
    ext = ExtractionResult(
        company_name="비활성 회사", business_number="123-45-67890", confidence=0.9,
    )
    assert rule_engine.match_company(session, ext) is None


# ===== evaluate (자동확정 분기) =====


def _full_extraction(**overrides):
    base = dict(
        document_type="직접생산확인증명서",
        document_type_code="DIRECT_PRODUCTION_CERT",
        company_name="㈜기린",
        business_number="123-45-67890",
        issue_date="2026-05-01",
        expiry_date="2028-04-30",
        certificate_number="X-1",
        issuer="중소기업유통센터",
        product_item="데스크톱컴퓨터",
        confidence=0.95,
    )
    base.update(overrides)
    return ExtractionResult(**base)


def test_evaluate_auto_confirm_pass(session, company):
    decision = rule_engine.evaluate(session, _full_extraction())
    assert decision.auto_confirm is True
    assert decision.reasons == []
    assert decision.company.id == company.id
    assert decision.document_type.code == "DIRECT_PRODUCTION_CERT"
    assert decision.issue_date == date(2026, 5, 1)
    assert decision.expiry_date == date(2028, 4, 30)


def test_evaluate_low_confidence(session, company):
    decision = rule_engine.evaluate(session, _full_extraction(confidence=0.5))
    assert decision.auto_confirm is False
    assert any("confidence" in r for r in decision.reasons)


def test_evaluate_unknown_doc_type_code(session, company):
    decision = rule_engine.evaluate(
        session, _full_extraction(document_type_code="UNKNOWN_CODE")
    )
    assert decision.auto_confirm is False
    assert any("document_type_code" in r for r in decision.reasons)
    assert decision.document_type is None


def test_evaluate_missing_company(session):
    # company fixture 사용 안 함 → companies 비어 있음.
    decision = rule_engine.evaluate(session, _full_extraction())
    assert decision.auto_confirm is False
    assert any("companies 테이블" in r for r in decision.reasons)


def test_evaluate_missing_required_field(session, company):
    # DIRECT_PRODUCTION_CERT required_fields 에 expiry_date 포함 → 없으면 거부.
    decision = rule_engine.evaluate(session, _full_extraction(expiry_date=None))
    assert decision.auto_confirm is False
    assert any("필수 필드 누락" in r for r in decision.reasons)


def test_evaluate_invalid_date_format(session, company):
    decision = rule_engine.evaluate(
        session, _full_extraction(expiry_date="2028.04.30")
    )
    assert decision.auto_confirm is False
    assert any("ISO 8601" in r for r in decision.reasons)


def test_evaluate_forwards_ai_review_reasons(session, company):
    decision = rule_engine.evaluate(
        session,
        _full_extraction(
            confidence=0.95,
            needs_review_reasons=["회사명이 흐릿함", "도장 인식 불가"],
        ),
    )
    # confidence/필드 다 OK 더라도 AI 가 review 사유를 보고했으면 거부.
    assert decision.auto_confirm is False
    assert any("AI: 회사명이 흐릿함" in r for r in decision.reasons)
    assert any("AI: 도장 인식 불가" in r for r in decision.reasons)


def test_evaluate_short_term_doc_no_expiry_required(session, company):
    # BUSINESS_REGISTRATION_CERT 는 required_fields=[company,bn,issue_date].
    # expiry_date 없어도 통과해야 한다.
    decision = rule_engine.evaluate(
        session,
        _full_extraction(
            document_type="사업자등록증명",
            document_type_code="BUSINESS_REGISTRATION_CERT",
            expiry_date=None,
            product_item=None,
        ),
    )
    assert decision.auto_confirm is True, decision.reasons

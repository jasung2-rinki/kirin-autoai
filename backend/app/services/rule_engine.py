"""Rule Engine — AI 추출 결과의 자동확정 가능 여부를 판정.

설계서 9장의 자동확정 기준:
  1. document_type_code 가 활성 document_types 후보에 존재.
  2. company_name 또는 business_number 가 companies 테이블과 매칭.
     - business_number 가 있으면 사업자번호 매칭이 회사명 매칭보다 우선.
  3. document_type 의 required_fields 충족.
  4. 발급일/만료일 ISO 8601 파싱 성공.
  5. confidence >= settings.auto_confirm_min_confidence (기본 0.90).
하나라도 부족하면 needs_review.

이 모듈은 순수 함수(또는 session 으로만 부수효과). DB write 는 registry_service 가 수행.
"""
from __future__ import annotations

import re
from dataclasses import dataclass, field
from datetime import date

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.db.models.company import Company
from app.db.models.document_type import DocumentType
from app.schemas.extraction import ExtractionResult


# ----- normalization helpers -----

_DIGITS = re.compile(r"\D+")
_COMPANY_PREFIXES = ("주식회사", "(주)", "㈜")


def normalize_business_number(s: str | None) -> str:
    """숫자만 추출. ``None`` 또는 빈 문자열은 ``""`` 반환."""
    if not s:
        return ""
    return _DIGITS.sub("", s)


def normalize_company_name(s: str | None) -> str:
    """공백 제거 + 흔한 법인 표기(주식회사/(주)/㈜) 제거 + 소문자화."""
    if not s:
        return ""
    out = re.sub(r"\s+", "", s)
    for prefix in _COMPANY_PREFIXES:
        out = out.replace(prefix, "")
    return out.lower()


def parse_iso_date(s: str | None) -> date | None:
    """YYYY-MM-DD 만 허용. 기타 포맷은 LLM 단계에서 정규화되므로 여기서는 엄격하게."""
    if not s:
        return None
    try:
        return date.fromisoformat(s)
    except ValueError:
        return None


# ----- decision dataclass -----


@dataclass
class RuleEngineDecision:
    auto_confirm: bool
    reasons: list[str] = field(default_factory=list)
    company: Company | None = None
    document_type: DocumentType | None = None
    issue_date: date | None = None
    expiry_date: date | None = None


# ----- core evaluation -----


def match_company(session: Session, extraction: ExtractionResult) -> Company | None:
    """business_number 우선, 회사명 fallback. exact-after-normalization 매칭."""
    bn = normalize_business_number(extraction.business_number)
    if bn:
        rows = (
            session.execute(
                select(Company).where(
                    Company.active.is_(True),
                    Company.business_number.is_not(None),
                )
            )
            .scalars()
            .all()
        )
        for c in rows:
            if normalize_business_number(c.business_number) == bn:
                return c

    name = (extraction.company_name or "").strip()
    if not name:
        return None
    norm = normalize_company_name(name)
    rows = (
        session.execute(select(Company).where(Company.active.is_(True)))
        .scalars()
        .all()
    )
    for c in rows:
        if normalize_company_name(c.canonical_name) == norm:
            return c
        for alias in c.aliases or []:
            if normalize_company_name(alias) == norm:
                return c
    return None


def evaluate(session: Session, extraction: ExtractionResult) -> RuleEngineDecision:
    """자동확정 가능 여부 판정."""
    settings = get_settings()
    reasons: list[str] = []

    # 1. confidence
    if extraction.confidence < settings.auto_confirm_min_confidence:
        reasons.append(
            f"AI confidence {extraction.confidence:.2f} "
            f"< 자동확정 임계 {settings.auto_confirm_min_confidence:.2f}"
        )

    # 2. document_type_code 매칭
    dt: DocumentType | None = None
    if extraction.document_type_code:
        dt = session.execute(
            select(DocumentType).where(
                DocumentType.code == extraction.document_type_code,
                DocumentType.active.is_(True),
            )
        ).scalar_one_or_none()
    if dt is None:
        reasons.append(
            f"document_type_code={extraction.document_type_code!r} 가 활성 후보에 없음"
        )

    # 3. 날짜 파싱
    issue_d = parse_iso_date(extraction.issue_date)
    expiry_d = parse_iso_date(extraction.expiry_date)
    if extraction.issue_date and issue_d is None:
        reasons.append(f"issue_date={extraction.issue_date!r} ISO 8601 파싱 실패")
    if extraction.expiry_date and expiry_d is None:
        reasons.append(f"expiry_date={extraction.expiry_date!r} ISO 8601 파싱 실패")

    # 4. required_fields
    if dt is not None:
        missing = _missing_required_fields(dt, extraction, issue_d, expiry_d)
        if missing:
            reasons.append(f"필수 필드 누락: {', '.join(missing)}")

    # 5. company match
    company = match_company(session, extraction)
    if company is None:
        reasons.append("companies 테이블에서 일치하는 회사를 찾지 못함")

    # 6. AI 가 직접 보고한 review reasons
    for r in extraction.needs_review_reasons or []:
        reasons.append(f"AI: {r}")

    return RuleEngineDecision(
        auto_confirm=len(reasons) == 0,
        reasons=reasons,
        company=company,
        document_type=dt,
        issue_date=issue_d,
        expiry_date=expiry_d,
    )


def _missing_required_fields(
    dt: DocumentType,
    extraction: ExtractionResult,
    issue_d: date | None,
    expiry_d: date | None,
) -> list[str]:
    required = list(dt.required_fields or [])
    missing: list[str] = []
    checks = {
        "company_name": bool((extraction.company_name or "").strip()),
        "business_number": bool((extraction.business_number or "").strip()),
        "issue_date": issue_d is not None,
        "expiry_date": expiry_d is not None,
        "certificate_number": bool((extraction.certificate_number or "").strip()),
        "product_item": bool((extraction.product_item or "").strip()),
    }
    for field in required:
        if not checks.get(field, True):
            missing.append(field)
    return missing

"""1차 MVP 6개 문서유형의 mock OCR 텍스트 + 기대 ExtractionResult.

각 fixture 는 (ocr_text, expected_extraction) 튜플로 제공된다.
실제 OCR/LLM 을 호출하지 않고 MockLLMProvider 의 by_text_contains 매핑에 등록해 사용.
"""
from __future__ import annotations

from app.schemas.extraction import ExtractionResult

# ----- 1. 직접생산확인증명서 (장기 인증형) -----

DIRECT_PRODUCTION_OCR = """
직접생산확인증명서

발급번호: 제2026-00001호
회사명: 주식회사 기린
사업자등록번호: 123-45-67890
대표자: 홍길동
품목: 데스크톱컴퓨터
유효기간: 2026.05.01 ~ 2028.04.30
발급기관: 중소기업유통센터
"""

DIRECT_PRODUCTION_EXTRACTION = ExtractionResult(
    document_type="직접생산확인증명서",
    document_type_code="DIRECT_PRODUCTION_CERT",
    company_name="주식회사 기린",
    business_number="123-45-67890",
    issue_date="2026-05-01",
    expiry_date="2028-04-30",
    certificate_number="제2026-00001호",
    issuer="중소기업유통센터",
    product_item="데스크톱컴퓨터",
    detected_keywords=["직접생산확인증명서", "중소기업유통센터"],
    confidence=0.95,
)


# ----- 2. 중소기업확인서 (장기 인증형) -----

SME_CONFIRMATION_OCR = """
중소기업확인서

증명서번호: 2026-SME-987654
회사명: 주식회사 기린
사업자등록번호: 123-45-67890
유효기간: 2026-01-01 ~ 2027-12-31
발급기관: 중소벤처기업부
"""

SME_CONFIRMATION_EXTRACTION = ExtractionResult(
    document_type="중소기업확인서",
    document_type_code="SME_CONFIRMATION",
    company_name="주식회사 기린",
    business_number="123-45-67890",
    issue_date="2026-01-01",
    expiry_date="2027-12-31",
    certificate_number="2026-SME-987654",
    issuer="중소벤처기업부",
    detected_keywords=["중소기업확인서", "유효기간"],
    confidence=0.95,
)


# ----- 3. 사업자등록증명 (단기 제출서류형 — expiry_date 없음) -----

BUSINESS_REG_OCR = """
사업자등록증명

상호: 주식회사 기린
사업자등록번호: 123-45-67890
대표자: 홍길동
발급일: 2026-05-01
발급기관: 국세청 홈택스
"""

BUSINESS_REG_EXTRACTION = ExtractionResult(
    document_type="사업자등록증명",
    document_type_code="BUSINESS_REGISTRATION_CERT",
    company_name="주식회사 기린",
    business_number="123-45-67890",
    issue_date="2026-05-01",
    expiry_date=None,  # required_fields 에 expiry_date 없음
    certificate_number=None,
    issuer="국세청",
    detected_keywords=["사업자등록증명", "홈택스"],
    confidence=0.95,
)


# ----- 4. 납세증명서 (단기) -----

TAX_PAYMENT_OCR = """
납세증명서 (국세)

상호: 주식회사 기린
사업자등록번호: 123-45-67890
발급일: 2026-05-01
유효기간: 2026-05-01 ~ 2026-08-01
발급기관: 국세청
"""

TAX_PAYMENT_EXTRACTION = ExtractionResult(
    document_type="납세증명서",
    document_type_code="TAX_PAYMENT_CERT",
    company_name="주식회사 기린",
    business_number="123-45-67890",
    issue_date="2026-05-01",
    expiry_date="2026-08-01",
    certificate_number=None,
    issuer="국세청",
    detected_keywords=["납세증명서", "국세", "유효기간"],
    confidence=0.95,
)


# ----- 5. 지방세완납증명서 (단기) -----

LOCAL_TAX_OCR = """
지방세 완납증명서

상호: 주식회사 기린
사업자등록번호: 123-45-67890
발급일: 2026-05-01
유효기간: 2026-05-01 ~ 2026-07-01
발급기관: 서울특별시
"""

LOCAL_TAX_EXTRACTION = ExtractionResult(
    document_type="지방세완납증명서",
    document_type_code="LOCAL_TAX_PAYMENT_CERT",
    company_name="주식회사 기린",
    business_number="123-45-67890",
    issue_date="2026-05-01",
    expiry_date="2026-07-01",
    issuer="서울특별시",
    detected_keywords=["지방세", "완납", "유효기간"],
    confidence=0.95,
)


# ----- 6. 4대보험 완납증명서 (단기) -----

FOUR_INSURANCE_OCR = """
4대보험 완납증명서

회사명: 주식회사 기린
사업자등록번호: 123-45-67890
발급일: 2026-05-01
유효기간: 2026-05-01 ~ 2026-08-01
발급기관: 국민건강보험공단
"""

FOUR_INSURANCE_EXTRACTION = ExtractionResult(
    document_type="4대보험 완납증명서",
    document_type_code="FOUR_MAJOR_INSURANCE_CERT",
    company_name="주식회사 기린",
    business_number="123-45-67890",
    issue_date="2026-05-01",
    expiry_date="2026-08-01",
    issuer="국민건강보험공단",
    detected_keywords=["4대보험", "완납증명서", "국민건강보험"],
    confidence=0.95,
)


ALL_DOCUMENTS = [
    ("DIRECT_PRODUCTION_CERT", DIRECT_PRODUCTION_OCR, DIRECT_PRODUCTION_EXTRACTION),
    ("SME_CONFIRMATION", SME_CONFIRMATION_OCR, SME_CONFIRMATION_EXTRACTION),
    ("BUSINESS_REGISTRATION_CERT", BUSINESS_REG_OCR, BUSINESS_REG_EXTRACTION),
    ("TAX_PAYMENT_CERT", TAX_PAYMENT_OCR, TAX_PAYMENT_EXTRACTION),
    ("LOCAL_TAX_PAYMENT_CERT", LOCAL_TAX_OCR, LOCAL_TAX_EXTRACTION),
    ("FOUR_MAJOR_INSURANCE_CERT", FOUR_INSURANCE_OCR, FOUR_INSURANCE_EXTRACTION),
]

"""LLM 추출 결과 Pydantic 스키마.

설계서 6장의 JSON schema 를 그대로 옮긴다.
- Anthropic / OpenAI / Mock provider 모두 이 동일한 스키마를 공유한다.
- Provider 는 이 모델의 ``model_json_schema()`` 를 그대로 tool/response_format 으로 전달한다.

날짜는 ISO 8601 (YYYY-MM-DD) 문자열로 받는다. 실제 date 변환은 Rule Engine (commit 4b) 에서 수행.
"""
from __future__ import annotations

from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class ExtractionResult(BaseModel):
    """LLM 이 OCR 텍스트로부터 추출한 구조화 결과.

    필드별 의미는 docs/design.md 6장 참고.
    """

    model_config = ConfigDict(
        json_schema_extra={
            "description": (
                "Structured fields extracted from a Korean government/business "
                "document. All fields except `detected_keywords`, `confidence`, "
                "and `needs_review_reasons` may be null when the document does "
                "not contain that information or when the model is uncertain."
            )
        }
    )

    document_type: str | None = Field(
        default=None,
        description="문서명 (예: 직접생산확인증명서). 인식 불가 시 null.",
    )
    document_type_code: str | None = Field(
        default=None,
        description=(
            "주어진 document_types 후보 중 하나의 code. "
            "후보에 없으면 null. 절대 새 code 를 만들어내지 말 것."
        ),
    )
    company_name: str | None = Field(default=None, description="문서에서 추출한 회사명.")
    business_number: str | None = Field(
        default=None,
        description="사업자등록번호. 형식 자유 (예: 000-00-00000). 없으면 null.",
    )
    issue_date: str | None = Field(
        default=None,
        description="발급일 (ISO 8601, YYYY-MM-DD). 인식 불가 시 null.",
    )
    expiry_date: str | None = Field(
        default=None,
        description="만료일/유효기간 종료일 (ISO 8601, YYYY-MM-DD). 인식 불가 시 null.",
    )
    certificate_number: str | None = Field(
        default=None,
        description="인증번호/확인번호/증명번호. 없으면 null.",
    )
    issuer: str | None = Field(default=None, description="발급기관명. 없으면 null.")
    product_item: str | None = Field(
        default=None,
        description="품목 또는 제품명 (직접생산확인증명서 등). 없으면 null.",
    )
    detected_keywords: list[str] = Field(
        default_factory=list,
        description="문서유형 판단의 근거가 된 키워드 목록.",
    )
    confidence: float = Field(
        ge=0.0,
        le=1.0,
        description="추출 전체 신뢰도 (0.0 ~ 1.0).",
    )
    needs_review_reasons: list[str] = Field(
        default_factory=list,
        description=(
            "AI 가 판단하기에 사람 검토가 필요한 사유 목록. "
            "예: '회사명이 흐릿함', '만료일 인식 불가', '품목이 여러 개로 보임' 등."
        ),
    )


class DocumentTypeHint(BaseModel):
    """LLM 에게 전달할 document_types 후보 정보.

    Provider 가 이 hint 목록을 system prompt 에 포함시켜
    `document_type_code` 가 반드시 후보 중 하나가 되도록 유도한다.
    """

    code: str
    name: str
    keywords: list[str] = Field(default_factory=list)


def extraction_json_schema() -> dict[str, Any]:
    """Anthropic tool / OpenAI response_format 에 그대로 전달 가능한 JSON Schema."""
    return ExtractionResult.model_json_schema()

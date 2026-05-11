"""LLMProvider 인터페이스 + 공통 프롬프트 빌더.

세 provider (Mock / Anthropic / OpenAI) 가 동일한 인터페이스와 동일한 Pydantic 스키마
(`app.schemas.extraction.ExtractionResult`) 를 공유한다.

시스템 프롬프트는 Provider 가 공유한다. OCR 텍스트의 언어(한국어)와 출력 제약(반드시 tool
호출 형태로만 응답)이 모두 여기서 정의된다.
"""
from __future__ import annotations

from abc import ABC, abstractmethod

from app.schemas.extraction import DocumentTypeHint, ExtractionResult


TOOL_NAME = "submit_document_extraction"
TOOL_DESCRIPTION = (
    "Submit the structured extraction result for the given Korean government / "
    "business document. Use this tool exactly once per document. All fields must "
    "follow the input schema. Dates must be ISO 8601 (YYYY-MM-DD)."
)


def build_system_prompt(hints: list[DocumentTypeHint]) -> str:
    """공통 system prompt.

    document_type_code 가 반드시 후보(hints) 중 하나가 되도록 강제하고, 한국 공문서의
    날짜·사업자번호 표기 변환 규칙을 명시한다.
    """
    hint_lines = []
    for h in hints:
        kws = ", ".join(h.keywords) if h.keywords else "(no keywords)"
        hint_lines.append(f"  - code={h.code} | name={h.name} | keywords=[{kws}]")
    hint_block = "\n".join(hint_lines) if hint_lines else "  (none)"

    return f"""\
당신은 한국 공공기관/세무서/지자체/공단이 발급한 한국어 공문서를 구조화 추출하는 어시스턴트입니다.
입력은 PDF/이미지에서 추출한 OCR 텍스트이며, OCR 오류(공백 누락, 줄바꿈 깨짐, 글자 인식 오류)가 있을 수 있습니다.

출력 규칙:
1. 반드시 도구(tool) `{TOOL_NAME}` 호출 형태로만 응답합니다. 자유 텍스트로 답하지 마세요.
2. `document_type_code` 는 아래 후보 중 정확히 일치하는 code 만 사용합니다. 후보에 없으면 null.
3. 날짜는 ISO 8601 (YYYY-MM-DD) 로 정규화합니다.
   - "2026년 5월 1일" → "2026-05-01"
   - "2026.05.01", "2026/05/01" 도 동일하게 변환.
4. 사업자번호는 원본 표기(예: 123-45-67890) 그대로 두되, 공백/특수문자 제거.
5. `confidence` 는 전체 추출 신뢰도. 다음 중 하나라도 해당하면 0.90 미만으로 낮추고
   `needs_review_reasons` 에 사유를 한국어로 1줄씩 적습니다:
   - 회사명/사업자번호가 OCR 오류로 흐릿함
   - 발급일·만료일 중 필요한 항목이 누락
   - 후보 document_type_code 와 매칭이 약함
   - 동일 문서 안에 여러 회사/품목이 보임
   - 품목이 명확하지 않음
6. 모르는 필드는 절대 추측해서 채우지 말고 null 을 반환합니다.

문서유형 후보 (document_type_code 는 반드시 이 목록에서만):
{hint_block}
"""


def build_user_prompt(ocr_text: str) -> str:
    return (
        "아래는 업로드된 문서의 OCR 추출 텍스트입니다. "
        "이 텍스트만 보고 추출을 수행하고, 도구를 호출해 결과를 제출하세요.\n\n"
        "---\n"
        f"{ocr_text}\n"
        "---\n"
    )


class LLMProvider(ABC):
    name: str = "base"

    @abstractmethod
    def extract(
        self,
        *,
        ocr_text: str,
        document_type_hints: list[DocumentTypeHint],
    ) -> ExtractionResult:
        """OCR 텍스트와 후보 문서유형 hints 로부터 ExtractionResult 를 만든다."""

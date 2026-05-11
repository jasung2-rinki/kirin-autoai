"""MockLLMProvider.

테스트와 LLM 키 없는 로컬 개발에서 사용. 동작 모드:

1. **override** 가 주어지면 모든 호출에 그대로 반환.
2. **by_text_contains** 매핑이 있으면 OCR 텍스트에 해당 키가 포함된 경우 매칭 결과 반환.
3. 위 둘 다 없으면 keyword heuristic: hints 중 keyword 가 OCR 텍스트에 가장 많이
   포함된 hint 를 document_type 으로 추정하고, confidence 는 0.5 미만으로 낮춰 자동확정이
   되지 않도록 한다 (Rule Engine 이 확인필요로 보냄).
"""
from __future__ import annotations

from app.providers.llm.base import LLMProvider
from app.schemas.extraction import DocumentTypeHint, ExtractionResult


class MockLLMProvider(LLMProvider):
    name = "mock"

    def __init__(
        self,
        *,
        override: ExtractionResult | None = None,
        by_text_contains: dict[str, ExtractionResult] | None = None,
    ) -> None:
        self._override = override
        self._by_text = by_text_contains or {}

    def set_result_for(self, text_contains: str, result: ExtractionResult) -> None:
        self._by_text[text_contains] = result

    def extract(
        self,
        *,
        ocr_text: str,
        document_type_hints: list[DocumentTypeHint],
    ) -> ExtractionResult:
        if self._override is not None:
            return self._override

        for key, result in self._by_text.items():
            if key and key in ocr_text:
                return result

        # ----- heuristic fallback -----
        best_hint: DocumentTypeHint | None = None
        best_matches: list[str] = []
        for hint in document_type_hints:
            matched = [kw for kw in hint.keywords if kw and kw in ocr_text]
            if len(matched) > len(best_matches):
                best_hint = hint
                best_matches = matched

        if best_hint is None:
            return ExtractionResult(
                confidence=0.0,
                needs_review_reasons=[
                    "mock provider: 후보 document_types 중 어느 keyword 도 매칭되지 않음",
                ],
            )

        return ExtractionResult(
            document_type=best_hint.name,
            document_type_code=best_hint.code,
            detected_keywords=best_matches,
            confidence=0.5,
            needs_review_reasons=[
                "mock provider: keyword heuristic 만으로 판단 — 실제 LLM 호출 아님",
            ],
        )

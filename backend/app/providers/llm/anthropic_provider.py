"""AnthropicProvider — Claude tool use 로 ExtractionResult 강제.

전략:
- `tools=[{ name: submit_document_extraction, input_schema: ExtractionResult schema }]`
- `tool_choice={"type": "tool", "name": "submit_document_extraction"}` 으로 강제 호출.
- 응답 content blocks 에서 ``tool_use`` 블록의 ``input`` 을 ExtractionResult 로 검증.

기본값: ``claude-sonnet-4-6`` (한국어 공문서 추출 안정성 우선).
"""
from __future__ import annotations

from app.providers.llm.base import (
    LLMProvider,
    TOOL_DESCRIPTION,
    TOOL_NAME,
    build_system_prompt,
    build_user_prompt,
)
from app.schemas.extraction import (
    DocumentTypeHint,
    ExtractionResult,
    extraction_json_schema,
)


class AnthropicProvider(LLMProvider):
    name = "anthropic"

    def __init__(
        self,
        *,
        api_key: str,
        model: str = "claude-sonnet-4-6",
        max_tokens: int = 2048,
    ) -> None:
        if not api_key:
            raise ValueError("AnthropicProvider requires ANTHROPIC_API_KEY")
        # 지연 import — 다른 provider 사용 시 SDK 가 없어도 동작.
        from anthropic import Anthropic

        self._client = Anthropic(api_key=api_key)
        self._model = model
        self._max_tokens = max_tokens

    def extract(
        self,
        *,
        ocr_text: str,
        document_type_hints: list[DocumentTypeHint],
    ) -> ExtractionResult:
        system_prompt = build_system_prompt(document_type_hints)
        user_prompt = build_user_prompt(ocr_text)

        tool = {
            "name": TOOL_NAME,
            "description": TOOL_DESCRIPTION,
            "input_schema": extraction_json_schema(),
        }

        message = self._client.messages.create(
            model=self._model,
            max_tokens=self._max_tokens,
            system=system_prompt,
            tools=[tool],
            tool_choice={"type": "tool", "name": TOOL_NAME},
            messages=[{"role": "user", "content": user_prompt}],
        )

        for block in message.content:
            # SDK 가 dict-like / object 양쪽으로 노출하는 경우 둘 다 처리.
            block_type = getattr(block, "type", None) or (
                block.get("type") if isinstance(block, dict) else None
            )
            if block_type != "tool_use":
                continue
            tool_name = getattr(block, "name", None) or (
                block.get("name") if isinstance(block, dict) else None
            )
            if tool_name != TOOL_NAME:
                continue
            tool_input = getattr(block, "input", None) or (
                block.get("input") if isinstance(block, dict) else None
            )
            if tool_input is None:
                continue
            return ExtractionResult.model_validate(tool_input)

        raise RuntimeError(
            "AnthropicProvider: model did not return the required tool_use call. "
            f"stop_reason={getattr(message, 'stop_reason', None)!r}"
        )

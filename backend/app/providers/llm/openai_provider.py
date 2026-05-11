"""OpenAIProvider — function tool 로 ExtractionResult 강제.

Anthropic 과 동일한 스키마/시스템 프롬프트를 공유한다. OpenAI 도 tool 강제 호출이
가능하므로 두 provider 의 응답 처리 흐름이 사실상 동일하다.

기본 모델: ``gpt-4o-mini`` (비용·속도 우선). 정확도가 부족하면 ``gpt-4o`` 또는
``gpt-4.1`` 류로 env 에서 교체.
"""
from __future__ import annotations

import json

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


class OpenAIProvider(LLMProvider):
    name = "openai"

    def __init__(self, *, api_key: str, model: str = "gpt-4o-mini") -> None:
        if not api_key:
            raise ValueError("OpenAIProvider requires OPENAI_API_KEY")
        # 지연 import.
        from openai import OpenAI

        self._client = OpenAI(api_key=api_key)
        self._model = model

    def extract(
        self,
        *,
        ocr_text: str,
        document_type_hints: list[DocumentTypeHint],
    ) -> ExtractionResult:
        system_prompt = build_system_prompt(document_type_hints)
        user_prompt = build_user_prompt(ocr_text)

        tool = {
            "type": "function",
            "function": {
                "name": TOOL_NAME,
                "description": TOOL_DESCRIPTION,
                "parameters": extraction_json_schema(),
            },
        }

        completion = self._client.chat.completions.create(
            model=self._model,
            messages=[
                {"role": "system", "content": system_prompt},
                {"role": "user", "content": user_prompt},
            ],
            tools=[tool],
            tool_choice={"type": "function", "function": {"name": TOOL_NAME}},
        )

        message = completion.choices[0].message
        tool_calls = getattr(message, "tool_calls", None) or []
        for call in tool_calls:
            fn = getattr(call, "function", None)
            if fn is None:
                continue
            if getattr(fn, "name", None) != TOOL_NAME:
                continue
            raw_args = getattr(fn, "arguments", None) or "{}"
            args = json.loads(raw_args) if isinstance(raw_args, str) else raw_args
            return ExtractionResult.model_validate(args)

        raise RuntimeError(
            "OpenAIProvider: model did not return the required tool_call. "
            f"finish_reason={completion.choices[0].finish_reason!r}"
        )

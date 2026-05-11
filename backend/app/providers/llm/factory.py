"""LLM provider factory.

env ``LLM_PROVIDER`` 값으로 선택:
- ``anthropic`` (기본): AnthropicProvider — Claude tool use.
- ``openai``         : OpenAIProvider — GPT function tool.
- ``mock``           : MockLLMProvider — 테스트/오프라인.

기본값을 anthropic 로 둔 이유: 한국어 공문서 추출의 안정성.
"""
from __future__ import annotations

from functools import lru_cache

from app.config import get_settings
from app.providers.llm.base import LLMProvider
from app.providers.llm.mock import MockLLMProvider


@lru_cache
def get_llm_provider() -> LLMProvider:
    settings = get_settings()
    choice = settings.llm_provider

    if choice == "mock":
        return MockLLMProvider()

    if choice == "anthropic":
        # 지연 import 로 SDK 미설치 환경에서도 mock/openai 가 동작하도록.
        from app.providers.llm.anthropic_provider import AnthropicProvider

        return AnthropicProvider(
            api_key=settings.anthropic_api_key,
            model=settings.anthropic_model,
        )

    if choice == "openai":
        from app.providers.llm.openai_provider import OpenAIProvider

        return OpenAIProvider(
            api_key=settings.openai_api_key,
            model=settings.openai_model,
        )

    raise ValueError(f"unknown LLM_PROVIDER: {choice!r}")

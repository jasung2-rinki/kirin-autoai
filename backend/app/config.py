from __future__ import annotations

from functools import lru_cache
from pathlib import Path
from typing import Literal

from pydantic import Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    """Application settings loaded from environment / .env file.

    설정값과 룰은 코드에 박지 않고 환경변수 또는 DB(system_rules, document_types)에서
    조정 가능하도록 설계한다. 이 클래스는 인프라/Provider 선택 등 부팅 시 필요한 값만 담는다.
    """

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    # App
    app_env: Literal["local", "dev", "prod"] = "local"
    app_debug: bool = True
    app_host: str = "0.0.0.0"
    app_port: int = 8000

    # Database
    database_url: str = "sqlite:///./cert.db"

    # Storage
    storage_provider: Literal["local", "s3", "gdrive"] = "local"
    storage_local_dir: Path = Path("./storage")

    # OCR
    ocr_provider: Literal["auto", "pdf_text", "tesseract", "mock"] = "auto"
    ocr_tesseract_lang: str = "kor+eng"
    ocr_min_text_length: int = 300

    # LLM — default Anthropic (한국어 공문서 추출 안정성 우선)
    llm_provider: Literal["anthropic", "openai", "mock"] = "anthropic"
    anthropic_api_key: str = ""
    anthropic_model: str = "claude-sonnet-4-6"
    openai_api_key: str = ""
    openai_model: str = "gpt-4o-mini"

    # Rule engine
    auto_confirm_min_confidence: float = Field(default=0.90, ge=0.0, le=1.0)

    # Upload limits (config 로 조정 가능)
    max_upload_size_bytes: int = 20 * 1024 * 1024  # 20MB
    max_page_count: int = 10
    # 'processing' 상태로 N 분 이상 방치된 row 는 앱 시작 시 error 로 마킹.
    stale_processing_minutes: int = 10


@lru_cache
def get_settings() -> Settings:
    return Settings()

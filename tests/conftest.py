"""Pytest fixtures.

세션 부팅:
    1. tmp_path 에 새 SQLite DB
    2. ``alembic upgrade head`` (사용자 결정: migration 으로 스키마 구성)
    3. 각 테스트 전 모든 테이블 truncate
    4. 각 테스트 전 ``seed_runner.run_seed`` (document_types 6종 보장)

사용자 명세 (commit 2 결정 6번):
    "테스트 fixture(conftest.py)는 alembic upgrade head → seed_runner 순서로 동일하게 호출"
"""
from __future__ import annotations

import importlib
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO_ROOT = Path(__file__).resolve().parent.parent
BACKEND_DIR = REPO_ROOT / "backend"


@pytest.fixture(scope="session", autouse=True)
def _bootstrap(tmp_path_factory):
    """세션당 한 번: env 설정 + alembic upgrade head."""
    db_dir = tmp_path_factory.mktemp("db")
    storage_dir = tmp_path_factory.mktemp("storage")
    db_path = db_dir / "test.db"

    os.environ["DATABASE_URL"] = f"sqlite:///{db_path.as_posix()}"
    os.environ["STORAGE_LOCAL_DIR"] = storage_dir.as_posix()
    os.environ["OCR_PROVIDER"] = "mock"
    os.environ["LLM_PROVIDER"] = "mock"
    os.environ["APP_DEBUG"] = "false"

    # backend 경로를 sys.path 에 추가 (app.* import 가능하도록).
    if str(BACKEND_DIR) not in sys.path:
        sys.path.insert(0, str(BACKEND_DIR))

    # app.config 의 lru_cache 초기화 후 alembic 실행.
    from app.config import get_settings

    get_settings.cache_clear()

    subprocess.check_call(
        [sys.executable, "-m", "alembic", "upgrade", "head"],
        cwd=str(BACKEND_DIR),
        env={**os.environ, "PYTHONIOENCODING": "utf-8"},
    )

    # DATABASE_URL 이 바뀌었으므로 session 모듈을 강제로 새로 로드.
    import app.db.session as session_mod

    importlib.reload(session_mod)
    yield


@pytest.fixture(autouse=True)
def _clean_db():
    """각 테스트 전: 모든 테이블 truncate + seed.

    document_types 는 seed_runner 가 다시 채운다 (force=False 면 비어있을 때만 insert).
    """
    from sqlalchemy import delete

    from app.db.base import Base
    from app.db.session import SessionLocal
    from app.seeds.seed_runner import run_seed

    with SessionLocal() as s:
        # FK 의존 역순으로 delete (sorted_tables 는 의존 순; reversed 가 안전).
        for table in reversed(Base.metadata.sorted_tables):
            s.execute(delete(table))
        s.commit()
        run_seed(s, force=False)

    # 라우터/서비스 안에서 캐싱된 storage provider 의 root_dir 도 새 STORAGE_LOCAL_DIR
    # 로 가리키도록 cache 초기화. (autouse 라 항상 깨끗한 상태로 시작)
    from app.providers.storage.factory import get_storage_provider

    get_storage_provider.cache_clear()
    yield


@pytest.fixture
def session():
    """function-scoped DB session."""
    from app.db.session import SessionLocal

    with SessionLocal() as s:
        yield s


@pytest.fixture
def company(session):
    """기본 테스트 회사: 주식회사 기린."""
    from app.db.models.company import Company

    c = Company(
        canonical_name="주식회사 기린",
        business_number="123-45-67890",
        aliases=["㈜기린", "기린", "KIRIN"],
        active=True,
    )
    session.add(c)
    session.commit()
    session.refresh(c)
    return c


@pytest.fixture
def mock_ocr(monkeypatch):
    """MockOCRProvider 를 factory 가 반환하도록 monkeypatch."""
    from app.providers.ocr.mock import MockOCRProvider

    instance = MockOCRProvider()
    import app.providers.ocr.factory as ocrf
    import app.services.extraction_service as es

    monkeypatch.setattr(ocrf, "get_ocr_provider", lambda: instance)
    monkeypatch.setattr(es, "get_ocr_provider", lambda: instance)
    return instance


@pytest.fixture
def mock_llm(monkeypatch):
    """MockLLMProvider 를 factory 가 반환하도록 monkeypatch."""
    from app.providers.llm.mock import MockLLMProvider

    instance = MockLLMProvider()
    import app.providers.llm.factory as llmf
    import app.services.extraction_service as es

    monkeypatch.setattr(llmf, "get_llm_provider", lambda: instance)
    monkeypatch.setattr(es, "get_llm_provider", lambda: instance)
    return instance


@pytest.fixture
def client(mock_ocr, mock_llm):
    """FastAPI TestClient — mock OCR/LLM 이 이미 주입된 상태."""
    from fastapi.testclient import TestClient

    from app.main import app

    return TestClient(app)

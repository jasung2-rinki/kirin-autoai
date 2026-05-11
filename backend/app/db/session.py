from __future__ import annotations

from collections.abc import Iterator

from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import Session, sessionmaker

from app.config import get_settings


def _build_engine() -> Engine:
    settings = get_settings()
    url = settings.database_url
    connect_args: dict = {}
    if url.startswith("sqlite"):
        # SQLite 는 기본적으로 동일 커넥션에서만 사용 가능. FastAPI 의 thread pool 에서
        # 안전하게 쓰려면 check_same_thread=False 설정이 필요하다.
        connect_args["check_same_thread"] = False
    return create_engine(url, connect_args=connect_args, future=True)


engine: Engine = _build_engine()
SessionLocal = sessionmaker(bind=engine, autoflush=False, autocommit=False, future=True)


def get_db() -> Iterator[Session]:
    """FastAPI dependency: per-request DB session."""
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

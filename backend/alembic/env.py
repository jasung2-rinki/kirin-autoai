"""Alembic environment.

DATABASE_URL 은 app.config(Settings) 에서 가져온다. alembic.ini 의 sqlalchemy.url 은 비워둔다.
모든 SQLAlchemy 모델은 app.db.base.Base.metadata 에 등록되며, 모델 모듈은
app.db.models.__init__ 에서 일괄 import 되어 metadata 가 채워진다.

NOTE: commit 1 시점에는 모델이 아직 없어 metadata 가 비어 있다.
      `alembic upgrade head` 는 통과하지만 마이그레이션 파일이 없으므로 실제로 변경되는 건 없다.
      commit 2 에서 0001_initial_schema.py 가 추가된다.
"""
from __future__ import annotations

import sys
from logging.config import fileConfig
from pathlib import Path

from alembic import context
from sqlalchemy import engine_from_config, pool

# alembic/ 의 부모(backend/) 를 sys.path 에 추가해 `app.*` import 가 가능하게 한다.
BACKEND_DIR = Path(__file__).resolve().parent.parent
if str(BACKEND_DIR) not in sys.path:
    sys.path.insert(0, str(BACKEND_DIR))

from app.config import get_settings  # noqa: E402
from app.db.base import Base  # noqa: E402

# commit 2 이후부터는 아래 import 가 모델 metadata 를 등록한다.
try:
    import app.db.models  # noqa: F401, E402
except ModuleNotFoundError:
    # commit 1 단계: 아직 models 패키지가 없음 — 안전하게 무시.
    pass


config = context.config

# 로깅 설정
if config.config_file_name is not None:
    fileConfig(config.config_file_name)

# DATABASE_URL 주입
settings = get_settings()
config.set_main_option("sqlalchemy.url", settings.database_url)

target_metadata = Base.metadata


def run_migrations_offline() -> None:
    url = config.get_main_option("sqlalchemy.url")
    context.configure(
        url=url,
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        render_as_batch=url.startswith("sqlite"),  # SQLite ALTER 제약 회피
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        is_sqlite = connection.dialect.name == "sqlite"
        context.configure(
            connection=connection,
            target_metadata=target_metadata,
            render_as_batch=is_sqlite,
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()

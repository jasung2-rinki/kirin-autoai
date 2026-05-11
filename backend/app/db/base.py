"""SQLAlchemy declarative base.

NOTE: 실제 모델 클래스는 commit 2에서 `app/db/models/` 아래에 추가된다.
Alembic의 `target_metadata` 는 이 모듈의 `Base.metadata` 를 참조하며,
모델 모듈은 `app/db/models/__init__.py` 에서 일괄 import 한다.
"""
from __future__ import annotations

from sqlalchemy.orm import DeclarativeBase


class Base(DeclarativeBase):
    pass

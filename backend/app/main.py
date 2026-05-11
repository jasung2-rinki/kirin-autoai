from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.health import router as health_router
from app.config import get_settings
from app.db.session import SessionLocal
from app.seeds.seed_runner import run_seed

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """앱 부팅 시 document_types seed 를 insert-only 로 실행한다.

    - admin 이 DB 에서 수정한 값은 보호된다 (기존 row 는 SKIP).
    - 수동 동기화가 필요하면 ``python -m app.seeds.seed_runner --force`` 를 사용한다.
    """
    try:
        with SessionLocal() as session:
            summary = run_seed(session, force=False)
            logger.info(str(summary))
    except Exception as exc:  # noqa: BLE001
        # 스키마가 아직 없는 경우(alembic upgrade 전)에도 앱은 떠야 한다.
        # /health 로 상태만 확인하고 운영자가 마이그레이션을 돌릴 수 있게.
        logger.warning("startup seed skipped: %s", exc)
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="cert-expiry-system",
        description="중소기업 인증서·서류 만료 자동관리 시스템 (1차 MVP)",
        version="0.1.0",
        debug=settings.app_debug,
        lifespan=lifespan,
    )

    app.include_router(health_router)

    # NOTE: 업로드/검토/관리대장/만료/갱신 라우터는 commit 4a~4c 에서 추가된다.

    return app


app = create_app()

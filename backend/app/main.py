from __future__ import annotations

import logging
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app.api.health import router as health_router
from app.api.routers.expiry import router as expiry_router
from app.api.routers.registry import router as registry_router
from app.api.routers.renewal import router as renewal_router
from app.api.routers.review import router as review_router
from app.api.routers.uploads import router as uploads_router
from app.config import get_settings
from app.db.session import SessionLocal
from app.seeds.seed_runner import run_seed
from app.services.recovery import recover_stale_processing

logger = logging.getLogger(__name__)


@asynccontextmanager
async def lifespan(app: FastAPI):
    """앱 부팅 시:
    1. document_types seed 를 insert-only 로 실행 (admin 수정값 보호).
    2. 'processing' 상태로 멈춘 row 를 복구.
    """
    try:
        with SessionLocal() as session:
            summary = run_seed(session, force=False)
            logger.info(str(summary))
    except Exception as exc:  # noqa: BLE001
        # 스키마가 아직 없는 경우(alembic upgrade 전)에도 앱은 떠야 한다.
        logger.warning("startup seed skipped: %s", exc)

    try:
        n = recover_stale_processing()
        if n:
            logger.warning("stale_processing recovery: marked %d row(s) as error", n)
    except Exception as exc:  # noqa: BLE001
        logger.warning("stale_processing recovery skipped: %s", exc)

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
    app.include_router(uploads_router)
    app.include_router(review_router)
    app.include_router(registry_router)
    app.include_router(expiry_router)
    app.include_router(renewal_router)

    return app


app = create_app()

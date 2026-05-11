from __future__ import annotations

from fastapi import FastAPI

from app.api.health import router as health_router
from app.config import get_settings


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="cert-expiry-system",
        description="중소기업 인증서·서류 만료 자동관리 시스템 (1차 MVP)",
        version="0.1.0",
        debug=settings.app_debug,
    )

    app.include_router(health_router)

    # NOTE: 업로드/검토/관리대장/만료/갱신 라우터는 commit 4a~4c 에서 추가된다.

    return app


app = create_app()

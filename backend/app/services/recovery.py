"""앱 시작 시 stale 'processing' row 복구.

BackgroundTasks 는 단일 프로세스 메모리 큐이므로 앱이 갑자기 종료되면 진행 중이던
파이프라인이 사라진다. 그 row 들은 ``processing`` 상태로 영원히 남게 되므로, 다음
시작 시 ``processing`` AND ``updated_at < now() - N분`` 인 row 를 ``error`` 로 마킹한다.

retry 엔드포인트로 사용자가 다시 큐에 넣을 수 있다.
"""
from __future__ import annotations

import logging
from datetime import datetime, timedelta, timezone

from sqlalchemy import select

from app.config import get_settings
from app.core.audit_log import audit
from app.db.models.document_file import (
    DocumentFile,
    FILE_STATUS_ERROR,
    FILE_STATUS_PROCESSING,
)
from app.db.session import SessionLocal

logger = logging.getLogger(__name__)


def recover_stale_processing() -> int:
    """``processing`` 상태로 ``stale_processing_minutes`` 이상 멈춘 row 를 error 로 마킹.

    반환: 복구한 row 개수.
    """
    settings = get_settings()
    cutoff = datetime.now(tz=timezone.utc) - timedelta(
        minutes=settings.stale_processing_minutes
    )

    with SessionLocal() as session:
        rows = (
            session.execute(
                select(DocumentFile).where(
                    DocumentFile.upload_status == FILE_STATUS_PROCESSING,
                    DocumentFile.updated_at < cutoff,
                )
            )
            .scalars()
            .all()
        )
        if not rows:
            return 0
        for row in rows:
            prev = row.upload_status
            row.upload_status = FILE_STATUS_ERROR
            row.last_error = "process restart (recovered stale 'processing' on startup)"
            audit(
                "document_file.status",
                id=row.id,
                before=prev,
                after=FILE_STATUS_ERROR,
                reason="stale_processing_recovery",
            )
        session.commit()
        logger.warning("recovered %d stale processing rows", len(rows))
        return len(rows)

"""Audit log helper.

1차 MVP 는 Python ``logging`` 모듈로 기록한다. 모든 자동 처리 상태 변경 (DocumentFile
status 전이, archived 처리, renewal_task 자동 생성·완료 등)을 한 줄의 구조화된 메시지로
남긴다.

TODO(2차/3차 확장):
- 별도 ``audit_logs`` 테이블 추가 (DB-backed, 검색 가능).
- actor_user_id, target_entity_type, target_entity_id, payload(JSON) 필드.
- /audit/logs API.
"""
from __future__ import annotations

import logging

_logger = logging.getLogger("audit")


def audit(event: str, /, **fields: object) -> None:
    """한 줄 audit log. e.g. audit('document_file.status', id=12, before='uploaded', after='processing')."""
    parts = " ".join(f"{k}={v!r}" for k, v in fields.items())
    _logger.info("AUDIT %s %s", event, parts)

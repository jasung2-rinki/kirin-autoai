"""LocalStorageProvider — MVP 기본 파일 저장소.

레이아웃: ``<STORAGE_LOCAL_DIR>/YYYY/MM/<uuid>_<sanitized_filename>``

특징:
- SHA-256 해시는 저장 시 계산해 DB 에 기록 (commit 4b 의 파일-해시 dedup 에서 사용).
- ``stored_path`` 는 ``STORAGE_LOCAL_DIR`` 기준 상대경로. DB 에 그대로 저장.
"""
from __future__ import annotations

import hashlib
import re
import uuid
from datetime import datetime, timezone
from pathlib import Path
from typing import BinaryIO

from app.providers.storage.base import StorageProvider, StoredFile


_UNSAFE_CHARS = re.compile(r"[^A-Za-z0-9._\-가-힣]")


def _sanitize_filename(name: str) -> str:
    """경로 분리자/제어문자 제거. 한글은 보존."""
    base = Path(name).name  # 디렉토리 분리자 제거
    return _UNSAFE_CHARS.sub("_", base) or "file"


class LocalStorageProvider(StorageProvider):
    def __init__(self, root_dir: Path) -> None:
        self._root = Path(root_dir).resolve()
        self._root.mkdir(parents=True, exist_ok=True)

    @property
    def root(self) -> Path:
        return self._root

    def save(self, *, original_filename: str, data: bytes) -> StoredFile:
        now = datetime.now(tz=timezone.utc)
        rel_dir = Path(f"{now.year:04d}") / f"{now.month:02d}"
        target_dir = self._root / rel_dir
        target_dir.mkdir(parents=True, exist_ok=True)

        safe_name = _sanitize_filename(original_filename)
        unique_name = f"{uuid.uuid4().hex}_{safe_name}"
        abs_path = target_dir / unique_name
        abs_path.write_bytes(data)

        digest = hashlib.sha256(data).hexdigest()
        rel_path = (rel_dir / unique_name).as_posix()
        return StoredFile(
            stored_path=rel_path,
            absolute_path=abs_path,
            size_bytes=len(data),
            sha256=digest,
        )

    def absolute_path(self, stored_path: str) -> Path:
        return (self._root / stored_path).resolve()

    def open(self, stored_path: str) -> BinaryIO:
        return self.absolute_path(stored_path).open("rb")

    def delete(self, stored_path: str) -> None:
        path = self.absolute_path(stored_path)
        if path.exists():
            path.unlink()

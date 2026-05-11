from __future__ import annotations

from functools import lru_cache

from app.config import get_settings
from app.providers.storage.base import StorageProvider
from app.providers.storage.local import LocalStorageProvider


@lru_cache
def get_storage_provider() -> StorageProvider:
    settings = get_settings()
    if settings.storage_provider == "local":
        return LocalStorageProvider(root_dir=settings.storage_local_dir)
    # TODO(2차 확장): S3StorageProvider, GoogleDriveStorageProvider
    raise NotImplementedError(
        f"storage_provider={settings.storage_provider!r} is not implemented in 1차 MVP. "
        "2차 확장에서 S3/GDrive provider 를 추가해야 한다."
    )

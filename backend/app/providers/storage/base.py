"""StorageProvider 인터페이스.

1차 MVP 는 LocalStorageProvider 만 구현한다.
2차 확장 자리: S3StorageProvider, GoogleDriveStorageProvider, NASStorageProvider.
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO


@dataclass
class StoredFile:
    """저장된 파일의 메타데이터."""

    stored_path: str
    """provider 가 식별하는 경로 (DB document_files.stored_path 에 들어가는 값)."""

    absolute_path: Path
    """OS 절대 경로. OCR provider 가 직접 읽을 때 사용."""

    size_bytes: int
    sha256: str


class StorageProvider(ABC):
    """파일 저장소 추상화. 구현체는 ``save`` / ``open`` / ``delete`` 만 제공하면 된다."""

    @abstractmethod
    def save(self, *, original_filename: str, data: bytes) -> StoredFile:
        """원본 데이터를 저장하고 메타데이터를 반환."""

    @abstractmethod
    def open(self, stored_path: str) -> BinaryIO:
        """저장된 파일을 binary read mode 로 연다. caller 가 close 책임."""

    @abstractmethod
    def absolute_path(self, stored_path: str) -> Path:
        """``stored_path`` 의 OS 절대 경로. OCR 입력용."""

    def delete(self, stored_path: str) -> None:  # noqa: B027 — optional override
        """기본 구현은 no-op. 필요한 provider 가 override."""
        return None

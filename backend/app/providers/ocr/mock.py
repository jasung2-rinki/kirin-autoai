"""MockOCRProvider — 테스트용.

파일 경로 → 텍스트 매핑을 미리 주입하거나, 단일 fixed_text 를 모든 호출에 반환한다.
"""
from __future__ import annotations

from pathlib import Path

from app.providers.ocr.base import OCRPage, OCRProvider, OCRResult


class MockOCRProvider(OCRProvider):
    name = "mock"

    def __init__(
        self,
        *,
        fixed_text: str | None = None,
        text_by_path: dict[str, str] | None = None,
    ) -> None:
        self._fixed = fixed_text
        self._by_path = text_by_path or {}

    def set_text_for(self, path: str | Path, text: str) -> None:
        self._by_path[str(path)] = text

    def extract(self, file_path: Path, *, mime_type: str | None = None) -> OCRResult:
        text = self._by_path.get(str(file_path), self._fixed or "")
        # 단일 페이지로 취급.
        return OCRResult(
            text=text.strip(),
            pages=[OCRPage(index=0, text=text)],
            page_count=1,
            provider_name=self.name,
        )

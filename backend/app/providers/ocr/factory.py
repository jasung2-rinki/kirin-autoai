"""OCR provider factory.

env ``OCR_PROVIDER`` 값에 따라 provider 를 선택한다.
- ``auto``       : PdfTextProvider 시도 → 텍스트 길이 < OCR_MIN_TEXT_LENGTH 면 Tesseract fallback.
- ``pdf_text``   : PdfTextProvider 만 사용.
- ``tesseract``  : Tesseract 만 사용.
- ``mock``       : MockOCRProvider (테스트용).
"""
from __future__ import annotations

from functools import lru_cache
from pathlib import Path

from app.config import get_settings
from app.providers.ocr.base import OCRProvider, OCRResult
from app.providers.ocr.mock import MockOCRProvider
from app.providers.ocr.pdf_text import PdfTextProvider
from app.providers.ocr.tesseract import TesseractProvider


class AutoOCRProvider(OCRProvider):
    """PDF 텍스트 레이어 우선, 부족하면 Tesseract fallback.

    이미지 파일(jpg/png/etc) 은 곧장 Tesseract 로 간다.
    """

    name = "auto"

    def __init__(
        self,
        *,
        pdf_text: OCRProvider,
        tesseract: OCRProvider,
        min_text_length: int,
    ) -> None:
        self._pdf_text = pdf_text
        self._tesseract = tesseract
        self._min = min_text_length

    def extract(self, file_path: Path, *, mime_type: str | None = None) -> OCRResult:
        suffix = file_path.suffix.lower()
        if suffix != ".pdf":
            return self._tesseract.extract(file_path, mime_type=mime_type)

        result = self._pdf_text.extract(file_path, mime_type=mime_type)
        if len(result.text) >= self._min:
            return result
        # fallback
        fb = self._tesseract.extract(file_path, mime_type=mime_type)
        # provider_name 에 fallback 흔적을 남긴다.
        fb.provider_name = f"{self.name}({self._pdf_text.name}->{self._tesseract.name})"
        return fb


@lru_cache
def get_ocr_provider() -> OCRProvider:
    settings = get_settings()
    choice = settings.ocr_provider
    if choice == "mock":
        return MockOCRProvider()
    if choice == "pdf_text":
        return PdfTextProvider()
    if choice == "tesseract":
        return TesseractProvider(lang=settings.ocr_tesseract_lang)
    if choice == "auto":
        return AutoOCRProvider(
            pdf_text=PdfTextProvider(),
            tesseract=TesseractProvider(lang=settings.ocr_tesseract_lang),
            min_text_length=settings.ocr_min_text_length,
        )
    raise ValueError(f"unknown OCR_PROVIDER: {choice!r}")

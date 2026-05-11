"""TesseractProvider — 이미지/스캔 PDF OCR.

요구사항:
- 시스템에 tesseract 가 설치되어 있어야 한다 (Windows: choco install tesseract,
  macOS: brew install tesseract, Ubuntu: apt install tesseract-ocr).
- 한국어 모델: tesseract-ocr-kor (기본 lang = "kor+eng").

PDF 입력은 pdf2image 로 페이지를 PNG 로 렌더 후 pytesseract 로 OCR.
이미지(JPG/PNG)는 바로 OCR.
"""
from __future__ import annotations

from pathlib import Path

from app.providers.ocr.base import OCRPage, OCRProvider, OCRResult


class TesseractProvider(OCRProvider):
    name = "tesseract"

    def __init__(self, lang: str = "kor+eng", dpi: int = 200) -> None:
        self._lang = lang
        self._dpi = dpi

    def extract(self, file_path: Path, *, mime_type: str | None = None) -> OCRResult:
        import pytesseract
        from PIL import Image

        suffix = file_path.suffix.lower()
        pages: list[OCRPage] = []

        if suffix == ".pdf":
            from pdf2image import convert_from_path

            images = convert_from_path(str(file_path), dpi=self._dpi)
            for idx, img in enumerate(images):
                txt = pytesseract.image_to_string(img, lang=self._lang)
                pages.append(OCRPage(index=idx, text=txt))
        else:
            img = Image.open(file_path)
            txt = pytesseract.image_to_string(img, lang=self._lang)
            pages.append(OCRPage(index=0, text=txt))

        full_text = "\n\n".join(p.text for p in pages).strip()
        return OCRResult(
            text=full_text,
            pages=pages,
            page_count=len(pages),
            provider_name=self.name,
        )

"""TesseractProvider — 이미지/스캔 PDF OCR.

요구사항:
- 시스템에 tesseract 가 설치되어 있어야 한다 (Windows: choco install tesseract,
  macOS: brew install tesseract, Ubuntu: apt install tesseract-ocr).
- 한국어 모델: tesseract-ocr-kor (기본 lang = "kor+eng").

PDF 입력은 PyMuPDF(fitz) 로 페이지를 PNG 로 렌더 후 pytesseract 로 OCR.
이미지(JPG/PNG)는 바로 OCR.

설계 메모:
  과거에는 pdf2image (Poppler 의존) 를 썼지만, Windows 에서 Poppler 별도 설치가
  번거롭고 누락 시 PDFInfoNotInstalledError 가 발생했다. PyMuPDF 는 pip 만으로
  자체 렌더링이 되므로 외부 바이너리 의존성을 제거할 수 있다.
"""
from __future__ import annotations

import io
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
            # PyMuPDF 로 페이지별 PNG 렌더 (Poppler 불필요).
            import pymupdf  # type: ignore[import-not-found]

            # 72 DPI 가 PDF 기본이므로 scale = target_dpi / 72.
            zoom = self._dpi / 72.0
            matrix = pymupdf.Matrix(zoom, zoom)
            with pymupdf.open(str(file_path)) as doc:
                for idx, page in enumerate(doc):
                    pix = page.get_pixmap(matrix=matrix, alpha=False)
                    img = Image.open(io.BytesIO(pix.tobytes("png")))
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

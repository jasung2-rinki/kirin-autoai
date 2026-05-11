"""PDF 텍스트 레이어 추출 (pdfplumber).

스캔본/이미지 PDF 는 텍스트 레이어가 없으므로 빈 결과가 나온다.
AutoOCRProvider 가 결과 길이를 보고 Tesseract fallback 을 결정한다.
"""
from __future__ import annotations

from pathlib import Path

from app.providers.ocr.base import OCRPage, OCRProvider, OCRResult


class PdfTextProvider(OCRProvider):
    name = "pdf_text"

    def extract(self, file_path: Path, *, mime_type: str | None = None) -> OCRResult:
        # 지연 import — pdfplumber 가 설치 안 된 환경에서도 다른 provider 는 동작하도록.
        import pdfplumber

        pages: list[OCRPage] = []
        with pdfplumber.open(str(file_path)) as pdf:
            for idx, page in enumerate(pdf.pages):
                txt = page.extract_text() or ""
                pages.append(OCRPage(index=idx, text=txt))

        full_text = "\n\n".join(p.text for p in pages).strip()
        return OCRResult(
            text=full_text,
            pages=pages,
            page_count=len(pages),
            provider_name=self.name,
        )

"""OCRProvider 인터페이스.

1차 MVP 구현체:
- PdfTextProvider     : PDF 텍스트 레이어 추출 (pdfplumber).
- TesseractProvider   : 이미지/스캔 PDF OCR (pytesseract).
- MockOCRProvider     : 테스트용 고정 텍스트.
- AutoOCRProvider     : PDF → PdfText 시도 후 부족하면 Tesseract fallback.

2차 확장 자리 (별도 file 로 추가 가능):
- GoogleDocumentAIProvider
- AzureDocumentIntelligenceProvider
"""
from __future__ import annotations

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from pathlib import Path


@dataclass
class OCRPage:
    index: int  # 0-based
    text: str


@dataclass
class OCRResult:
    text: str
    """전체 문서의 plain text. 페이지 간 두 줄바꿈으로 join."""

    pages: list[OCRPage] = field(default_factory=list)
    page_count: int = 0
    provider_name: str = ""
    """결과를 만든 provider 이름. document_files.extraction_json 에 기록될 수 있다."""

    def to_dict(self) -> dict:
        return {
            "provider": self.provider_name,
            "page_count": self.page_count,
            "pages": [{"index": p.index, "text": p.text} for p in self.pages],
        }


class OCRProvider(ABC):
    name: str = "base"

    @abstractmethod
    def extract(self, file_path: Path, *, mime_type: str | None = None) -> OCRResult:
        """파일에서 텍스트를 추출."""

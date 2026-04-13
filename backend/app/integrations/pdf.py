from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

try:
    import pymupdf
except ImportError:  # pragma: no cover
    import fitz as pymupdf  # type: ignore


@dataclass(slots=True)
class ParsedPdfPage:
    page_number: int
    page_label: str
    text: str


def extract_pdf_pages(file_path: Path) -> list[ParsedPdfPage]:
    pages: list[ParsedPdfPage] = []
    with pymupdf.open(file_path) as pdf:
        for page_index in range(pdf.page_count):
            page_number = page_index + 1
            page = pdf.load_page(page_index)
            raw_text = page.get_text("text") or ""
            text = raw_text if raw_text.strip() else ""
            pages.append(
                ParsedPdfPage(
                    page_number=page_number,
                    page_label=str(page.get_label() or page_number),
                    text=text,
                )
            )
    return pages


def extract_pdf_page_text(file_path: Path, page_number: int) -> tuple[str, str, int]:
    with pymupdf.open(file_path) as pdf:
        if page_number < 1 or page_number > pdf.page_count:
            raise IndexError("Page number out of range")
        page = pdf.load_page(page_number - 1)
        raw_text = page.get_text("text") or ""
        text = raw_text if raw_text.strip() else ""
        return text, str(page.get_label() or page_number), pdf.page_count

from __future__ import annotations

import hashlib
from pathlib import Path

from backend.app.infrastructure.files.pdf import ParsedPdfPage, extract_pdf_pages


def parse_pdf_document(file_path: Path) -> tuple[list[ParsedPdfPage], str]:
    pages = extract_pdf_pages(file_path)
    return pages, sha256_file(file_path)


def sha256_file(file_path: Path) -> str:
    hasher = hashlib.sha256()
    with file_path.open("rb") as handle:
        while chunk := handle.read(1024 * 1024):
            hasher.update(chunk)
    return hasher.hexdigest()

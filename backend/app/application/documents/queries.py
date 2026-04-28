from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.errors import NotFoundError
from backend.app.domain.documents.rules import ensure_preview_available
from backend.app.infrastructure.db.models import Document, DocumentPage
from backend.app.schemas.document import DocumentPreviewResponse


@dataclass(slots=True)
class DocumentFile:
    path: Path
    file_name: str
    media_type: str = "application/pdf"


class DocumentContentQuery:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_file(self, document_id: str) -> DocumentFile:
        document = self.db.get(Document, document_id)
        if document is None:
            raise NotFoundError("Document not found")

        path = Path(document.storage_path).expanduser().resolve(strict=False)
        if not path.exists():
            raise NotFoundError("Document file not found")

        return DocumentFile(path=path, file_name=document.file_name)


class DocumentPreviewQuery:
    def __init__(self, db: Session) -> None:
        self.db = db

    def get_preview(self, document_id: str, page_number: int) -> DocumentPreviewResponse:
        document = self.db.get(Document, document_id)
        if document is None:
            raise NotFoundError("Document not found")
        ensure_preview_available(document.parse_status)

        page = self.db.scalar(
            select(DocumentPage).where(
                DocumentPage.doc_id == document.id,
                DocumentPage.page_number == page_number,
            )
        )
        if page is None:
            raise NotFoundError("Page cache not found")

        return DocumentPreviewResponse(
            document_id=document.id,
            default_page=page_number,
            page_text=page.page_text,
        )

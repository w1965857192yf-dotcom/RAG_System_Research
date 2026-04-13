from __future__ import annotations

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.db.models import Document, DocumentPage
from backend.app.schemas.document import DocumentPreviewResponse


def build_pdf_preview(db: Session, document: Document, page_number: int) -> DocumentPreviewResponse:
    if document.parse_status != "ingested":
        raise HTTPException(
            status_code=status.HTTP_409_CONFLICT,
            detail="Document pages are not available until ingest completes.",
        )

    page = db.scalar(
        select(DocumentPage).where(
            DocumentPage.doc_id == document.id,
            DocumentPage.page_number == page_number,
        )
    )
    if page is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Page cache not found")

    return DocumentPreviewResponse(
        document_id=document.id,
        default_page=page_number,
        page_text=page.page_text,
    )

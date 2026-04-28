from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.infrastructure.db.models import ChatSession, Document, DocumentChunk, DocumentPage


class DocumentRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def list_documents(self) -> list[Document]:
        return list(
            self.db.scalars(
                select(Document).order_by(Document.updated_at.desc(), Document.created_at.desc())
            ).all()
        )

    def get(self, document_id: str) -> Document | None:
        return self.db.get(Document, document_id)

    def get_preferred(self) -> Document | None:
        document = self.db.scalar(
            select(Document)
            .where(Document.parse_status == "ingested")
            .order_by(Document.updated_at.desc(), Document.created_at.desc())
        )
        if document is not None:
            return document
        return self.db.scalar(select(Document).order_by(Document.updated_at.desc(), Document.created_at.desc()))

    def has_cached_ingest(self, document_id: str) -> bool:
        has_chunks = self.db.scalar(select(DocumentChunk.id).where(DocumentChunk.doc_id == document_id).limit(1))
        has_pages = self.db.scalar(select(DocumentPage.id).where(DocumentPage.doc_id == document_id).limit(1))
        return bool(has_chunks or has_pages)

    def delete_cached_ingest(self, document_id: str) -> None:
        self.db.query(DocumentChunk).filter(DocumentChunk.doc_id == document_id).delete()
        self.db.query(DocumentPage).filter(DocumentPage.doc_id == document_id).delete()

    def add(self, document: Document) -> None:
        self.db.add(document)

    def add_pages_and_chunks(self, pages: list[DocumentPage], chunks: list[DocumentChunk]) -> None:
        self.db.add_all(pages)
        self.db.add_all(chunks)

    def clear_active_document(self, document_id: str) -> None:
        sessions = self.db.scalars(select(ChatSession).where(ChatSession.active_document_id == document_id)).all()
        for session in sessions:
            session.active_document_id = None

    def delete(self, document: Document) -> None:
        self.db.delete(document)

from __future__ import annotations

import json
from pathlib import Path
from types import SimpleNamespace

import pytest
from sqlalchemy import select

from backend.app.application.documents.service import DocumentService
from backend.app.infrastructure.db.models import Document, DocumentChunk, DocumentPage
from backend.app.schemas.document import DocumentIngestRequest
from backend.tests.conftest import create_document


def _seed_cached_ingest(session_factory, document_id: str) -> None:
    with session_factory() as db:
        db.add(
            DocumentPage(
                doc_id=document_id,
                page_number=1,
                page_label="1",
                page_text="old cached page",
                text_length=len("old cached page"),
            )
        )
        db.add(
            DocumentChunk(
                chunk_id="chunk-old-1",
                doc_id=document_id,
                doc_name="Regression Doc",
                chunk_index=1,
                chunk_type="page",
                text_content="old cached page",
                text_length=len("old cached page"),
                page_num=1,
                page_start=1,
                page_end=1,
                page_list_json=json.dumps([1]),
                default_page=1,
                source_chunk_ids=None,
                embedding_model="deterministic",
                vector_store_id="vec-old-1",
                file_url=f"/api/documents/{document_id}/content",
                start_char=0,
                end_char=len("old cached page"),
                status="ready",
            )
        )
        db.commit()


class FailingEmbeddingProvider:
    backend_name = "failing-test-embedding"

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        raise RuntimeError("embedding boom")


class NoopVectorStore:
    available = False

    def upsert(self, points) -> bool:
        return False

    def delete_document(self, document_id: str) -> None:
        return None


def _build_service_with_failing_embedding(db, page_text: str) -> DocumentService:
    return DocumentService(
        db,
        embedding_provider=FailingEmbeddingProvider(),
        vector_store=NoopVectorStore(),
        parse_pdf=lambda _path: ([SimpleNamespace(page_number=1, page_label="1", text=page_text)], "new-hash"),
    )


def test_initial_ingest_marks_document_failed_when_embedding_generation_errors(
    client,
    tmp_path: Path,
) -> None:
    _, session_factory = client
    pdf_path = tmp_path / "embedding-failure.pdf"
    pdf_path.write_bytes(b"%PDF-1.4\n%fake")
    document = create_document(
        session_factory,
        display_name="Embedding Failure",
        storage_path=str(pdf_path),
        parse_status="registered",
        total_pages=0,
        metadata={},
    )

    with session_factory() as db:
        service = _build_service_with_failing_embedding(db, "new page text")
        with pytest.raises(RuntimeError, match="embedding boom"):
            service.ingest_document(document.id, DocumentIngestRequest(force_reingest=True))

    with session_factory() as db:
        refreshed = db.get(Document, document.id)
        assert refreshed is not None
        assert refreshed.parse_status == "failed"
        metadata = json.loads(refreshed.metadata_json or "{}")
        assert metadata["error"] == "embedding boom"
        assert db.scalars(select(DocumentPage).where(DocumentPage.doc_id == document.id)).all() == []
        assert db.scalars(select(DocumentChunk).where(DocumentChunk.doc_id == document.id)).all() == []


def test_failed_reingest_keeps_last_good_cache_intact(
    client,
    tmp_path: Path,
) -> None:
    _, session_factory = client
    pdf_path = tmp_path / "reingest-failure.pdf"
    pdf_path.write_bytes(b"%PDF-1.4\n%fake")
    document = create_document(
        session_factory,
        display_name="Regression Doc",
        storage_path=str(pdf_path),
        parse_status="ingested",
        total_pages=1,
        metadata={"page_count": 1, "node_count": 1},
    )
    _seed_cached_ingest(session_factory, document.id)

    with session_factory() as db:
        service = _build_service_with_failing_embedding(db, "replacement page text")
        with pytest.raises(RuntimeError, match="embedding boom"):
            service.ingest_document(document.id, DocumentIngestRequest(force_reingest=True))

    with session_factory() as db:
        refreshed = db.get(Document, document.id)
        assert refreshed is not None
        assert refreshed.parse_status == "ingested"
        assert refreshed.total_pages == 1
        assert refreshed.file_hash == "hash"
        metadata = json.loads(refreshed.metadata_json or "{}")
        assert metadata["page_count"] == 1
        pages = db.scalars(select(DocumentPage).where(DocumentPage.doc_id == document.id)).all()
        chunks = db.scalars(select(DocumentChunk).where(DocumentChunk.doc_id == document.id)).all()
        assert len(pages) == 1
        assert len(chunks) == 1
        assert pages[0].page_text == "old cached page"
        assert chunks[0].text_content == "old cached page"

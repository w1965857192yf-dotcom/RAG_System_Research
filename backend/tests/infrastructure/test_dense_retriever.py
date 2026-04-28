from __future__ import annotations

import json

from backend.app.core.config import Settings
from backend.app.infrastructure.db.models import DocumentChunk
from backend.app.infrastructure.retrieval.dense_retriever import DenseRetriever


def test_dense_retriever_returns_no_evidence_when_vector_store_is_unavailable(client) -> None:
    _, session_factory = client

    with session_factory() as db:
        db.add(
            DocumentChunk(
                chunk_id="chunk-1",
                doc_id="doc-1",
                doc_name="Test Doc",
                chunk_index=1,
                chunk_type="page",
                text_content="This chunk mentions an unrelated frontend framework.",
                text_length=56,
                page_num=1,
                page_start=1,
                page_end=1,
                page_list_json=json.dumps([1]),
                default_page=1,
                source_chunk_ids=None,
                embedding_model="deterministic",
                vector_store_id="vec-1",
                file_url="/api/documents/doc-1/content",
                start_char=0,
                end_char=56,
                status="ready",
            )
        )
        db.commit()

        result = DenseRetriever(db, Settings(qdrant_url="")).retrieve("doc-1", "database indexing strategy")

    assert result.references == []
    assert result.chunks == []
    assert result.trace["strategy"] == "vector_store_unavailable"
    assert result.trace["grounded"] is False

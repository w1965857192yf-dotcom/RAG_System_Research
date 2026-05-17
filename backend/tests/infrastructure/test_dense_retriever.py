from __future__ import annotations

import json
from types import SimpleNamespace

from backend.app.core.config import Settings
from backend.app.infrastructure.db.models import DocumentChunk
from backend.app.infrastructure.retrieval import dense_retriever
from backend.app.infrastructure.retrieval.dense_retriever import DenseRetriever
from backend.app.infrastructure.vector import qdrant_store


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


def test_dense_retriever_filters_results_below_min_score(client, monkeypatch) -> None:
    _, session_factory = client

    class FakeEmbeddingProvider:
        def __init__(self, settings) -> None:
            pass

        def embed_text(self, text: str) -> list[float]:
            return [1.0, 0.0]

    class FakeVectorStore:
        last_instance = None
        available = True

        def __init__(self, settings) -> None:
            self.score_threshold = None
            FakeVectorStore.last_instance = self

        def search(
            self,
            vector: list[float],
            document_id: str,
            limit: int,
            score_threshold: float | None = None,
        ) -> list[dict[str, object]]:
            self.score_threshold = score_threshold
            return [
                {"chunk_id": "chunk-low", "score": 0.4},
                {"chunk_id": "chunk-high", "score": 0.9},
            ]

    monkeypatch.setattr(dense_retriever, "EmbeddingProvider", FakeEmbeddingProvider)
    monkeypatch.setattr(dense_retriever, "QdrantGateway", FakeVectorStore)

    with session_factory() as db:
        for chunk_id, text in (
            ("chunk-low", "low relevance chunk"),
            ("chunk-high", "high relevance chunk"),
        ):
            db.add(
                DocumentChunk(
                    chunk_id=chunk_id,
                    doc_id="doc-1",
                    doc_name="Test Doc",
                    chunk_index=1,
                    chunk_type="page",
                    text_content=text,
                    text_length=len(text),
                    page_num=1,
                    page_start=1,
                    page_end=1,
                    page_list_json=json.dumps([1]),
                    default_page=1,
                    source_chunk_ids=None,
                    embedding_model="deterministic",
                    vector_store_id=f"vec-{chunk_id}",
                    file_url="/api/documents/doc-1/content",
                    start_char=0,
                    end_char=len(text),
                    status="ready",
                )
            )
        db.commit()

        settings = SimpleNamespace(top_k=3, reference_limit=3, retrieval_min_score=0.75)
        result = DenseRetriever(db, settings).retrieve("doc-1", "query")

    assert [chunk.chunk_id for chunk in result.chunks] == ["chunk-high"]
    assert FakeVectorStore.last_instance.score_threshold == 0.75
    assert result.trace["score_threshold"] == 0.75
    assert result.trace["candidate_hit_count"] == 2
    assert result.trace["filtered_hit_count"] == 1


def test_qdrant_search_forwards_score_threshold(monkeypatch) -> None:
    captured: dict[str, object] = {}

    class FakeClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def query_points(self, **kwargs):
            captured.update(kwargs)
            return SimpleNamespace(points=[])

    class FakeMatchValue:
        def __init__(self, value: str) -> None:
            self.value = value

    class FakeFieldCondition:
        def __init__(self, key: str, match: FakeMatchValue) -> None:
            self.key = key
            self.match = match

    class FakeFilter:
        def __init__(self, must: list[FakeFieldCondition]) -> None:
            self.must = must

    monkeypatch.setattr(qdrant_store, "QdrantClient", FakeClient)
    monkeypatch.setattr(qdrant_store, "MatchValue", FakeMatchValue)
    monkeypatch.setattr(qdrant_store, "FieldCondition", FakeFieldCondition)
    monkeypatch.setattr(qdrant_store, "Filter", FakeFilter)

    gateway = qdrant_store.QdrantGateway(Settings(qdrant_url="memory://qdrant"))
    gateway.search([1.0, 0.0], "doc-1", 3, score_threshold=0.42)

    assert captured["score_threshold"] == 0.42

from __future__ import annotations

import json
import time

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.config import Settings
from backend.app.domain.retrieval.contracts import RetrievalResult, RetrievedChunk
from backend.app.infrastructure.db.models import DocumentChunk
from backend.app.infrastructure.llm.embeddings import EmbeddingProvider
from backend.app.infrastructure.retrieval.reference_builder import build_reference_item
from backend.app.infrastructure.vector.qdrant_store import QdrantGateway


class DenseRetriever:
    def __init__(self, db: Session, settings: Settings) -> None:
        self.db = db
        self.settings = settings
        self.embedding_provider = EmbeddingProvider(settings)
        self.vector_store = QdrantGateway(settings)

    def retrieve(self, document_id: str, query: str) -> RetrievalResult:
        started = time.perf_counter()
        if not self.vector_store.available:
            return _build_result(chunks=[], strategy="vector_store_unavailable", started=started)

        query_vector = self.embedding_provider.embed_text(query)
        chunks = self._retrieve_from_qdrant(document_id, query_vector)
        chunks = chunks[: self.reference_limit]
        return _build_result(chunks=chunks, strategy="dense_qdrant", started=started)


    @property
    def reference_limit(self) -> int:
        return max(1, self.settings.reference_limit)

    def _retrieve_from_qdrant(self, document_id: str, query_vector: list[float]) -> list[RetrievedChunk]:
        payloads = self.vector_store.search(query_vector, document_id, self.settings.top_k)
        if not payloads:
            return []
        chunk_ids = [str(item["chunk_id"]) for item in payloads if item.get("chunk_id")]
        if not chunk_ids:
            return []
        rows = self.db.scalars(select(DocumentChunk).where(DocumentChunk.chunk_id.in_(chunk_ids))).all()
        row_by_id = {row.chunk_id: row for row in rows}
        results: list[RetrievedChunk] = []
        for payload in payloads:
            chunk_id = str(payload.get("chunk_id") or "")
            row = row_by_id.get(chunk_id)
            if row is None:
                continue
            results.append(self._row_to_chunk(row, float(payload.get("score") or 0.0)))
        return results

    @staticmethod
    def _row_to_chunk(row: DocumentChunk, score: float) -> RetrievedChunk:
        pages = json.loads(row.page_list_json) if row.page_list_json else [row.default_page]
        return RetrievedChunk(
            chunk_id=row.chunk_id,
            doc_id=row.doc_id,
            doc_name=row.doc_name,
            chunk_type=row.chunk_type,
            file_url=row.file_url,
            pages=list(pages),
            default_page=row.default_page,
            text=row.text_content,
            score=score,
            preview_text=" ".join(row.text_content.split())[:240],
        )


def _build_result(*, chunks: list[RetrievedChunk], strategy: str, started: float) -> RetrievalResult:
    references = [build_reference_item(chunk) for chunk in chunks]
    duration_ms = int((time.perf_counter() - started) * 1000)
    return RetrievalResult(
        references=references,
        chunks=chunks,
        trace={
            "mode": "rag",
            "retrieved_count": len(chunks),
            "top_score": max((chunk.score for chunk in chunks), default=None),
            "grounded": bool(chunks),
            "duration_ms": duration_ms,
            "strategy": strategy,
            "rerank_enabled": False,
            "hybrid_enabled": False,
            "bridge_hit_count": 0,
        },
    )

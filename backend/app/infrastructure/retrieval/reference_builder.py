from __future__ import annotations

from backend.app.domain.retrieval.contracts import Reference, RetrievedChunk


def build_reference_item(chunk: RetrievedChunk) -> Reference:
    return Reference(
        chunk_id=chunk.chunk_id,
        chunk_type=chunk.chunk_type,
        doc_id=chunk.doc_id,
        doc_name=chunk.doc_name,
        file_url=chunk.file_url,
        pages=chunk.pages,
        default_page=chunk.default_page,
        score=round(chunk.score, 4),
        preview_text=chunk.preview_text,
    )

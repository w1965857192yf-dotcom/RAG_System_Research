from __future__ import annotations

from backend.app.domain.retrieval.contracts import RetrievedChunk
from backend.app.schemas.common import ReferenceItem
from backend.app.serializers.presenters import build_reference_item as build_presented_reference_item


def build_reference_item(chunk: RetrievedChunk) -> ReferenceItem:
    return build_presented_reference_item(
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

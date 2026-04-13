from __future__ import annotations

from dataclasses import dataclass, field

from backend.app.schemas.common import ReferenceItem


@dataclass(slots=True)
class RetrievedChunk:
    chunk_id: str
    doc_id: str
    doc_name: str
    chunk_type: str
    file_url: str
    pages: list[int]
    default_page: int
    text: str
    score: float
    preview_text: str


@dataclass(slots=True)
class RetrievalResult:
    references: list[ReferenceItem] = field(default_factory=list)
    chunks: list[RetrievedChunk] = field(default_factory=list)
    trace: dict[str, object] = field(default_factory=dict)

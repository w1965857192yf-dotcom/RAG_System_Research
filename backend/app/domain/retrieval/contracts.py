from __future__ import annotations

from dataclasses import dataclass, field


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
class Reference:
    chunk_id: str
    chunk_type: str
    doc_id: str
    doc_name: str
    file_url: str
    pages: list[int]
    default_page: int
    preview_text: str
    score: float | None = None


@dataclass(slots=True)
class RetrievalResult:
    references: list[Reference] = field(default_factory=list)
    chunks: list[RetrievedChunk] = field(default_factory=list)
    trace: dict[str, object] = field(default_factory=dict)

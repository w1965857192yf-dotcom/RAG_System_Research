from __future__ import annotations

from pydantic import BaseModel, ConfigDict, Field


class DocumentDigest(BaseModel):
    id: str
    display_name: str
    file_name: str
    file_url: str
    parse_status: str


class ReferenceItem(BaseModel):
    model_config = ConfigDict(extra="ignore")

    chunk_id: str
    chunk_type: str
    doc_id: str
    doc_name: str
    file_url: str
    pages: list[int] = Field(default_factory=list)
    default_page: int
    score: float | None = None
    preview_text: str


class RetrievalTrace(BaseModel):
    mode: str
    retrieved_count: int = 0
    top_score: float | None = None
    grounded: bool = False
    duration_ms: int = 0
    strategy: str
    rerank_enabled: bool = False
    hybrid_enabled: bool = False
    bridge_hit_count: int = 0


class TraceSummary(BaseModel):
    intent: str
    rewritten_question: str
    hit_count: int
    top_score: float | None = None
    duration_ms: int
    grounded: bool

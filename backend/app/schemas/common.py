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
    model_config = ConfigDict(extra="allow")

    mode: str
    retrieved_count: int = 0
    top_score: float | None = None
    grounded: bool = False
    duration_ms: int = 0
    strategy: str
    score_threshold: float | None = None
    candidate_hit_count: int = 0
    filtered_hit_count: int = 0
    rerank_enabled: bool = False
    hybrid_enabled: bool = False
    bridge_hit_count: int = 0
    query_type: str | None = None
    needs_memory: bool | None = None
    needs_rewrite: bool | None = None
    needs_doc_retrieval: bool | None = None
    context_strategy: str | None = None
    selected_memory_ids: list[str] = Field(default_factory=list)
    memory_hit_count: int = 0
    rewrite_used_memory: bool = False
    memory_ambiguous: bool = False


class TraceSummary(BaseModel):
    intent: str
    rewritten_question: str
    hit_count: int
    top_score: float | None = None
    duration_ms: int
    grounded: bool

from __future__ import annotations

from dataclasses import dataclass, field
from datetime import datetime

from backend.app.domain.documents.types import DocumentSnapshot


@dataclass(slots=True)
class ChatMessageSnapshot:
    id: str
    session_id: str
    role: str
    content: str
    intent: str | None = None
    rewritten_question: str | None = None
    references_json: str | None = None
    retrieval_trace_json: str | None = None
    created_at: datetime | None = None


@dataclass(slots=True)
class SessionSnapshot:
    id: str
    title: str
    active_document_id: str | None
    active_document: DocumentSnapshot | None
    messages: list[ChatMessageSnapshot] = field(default_factory=list)
    is_pinned: bool = False

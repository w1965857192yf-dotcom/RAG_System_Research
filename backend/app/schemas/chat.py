from __future__ import annotations

from datetime import datetime
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from backend.app.schemas.common import ReferenceItem, TraceSummary


class ChatQueryRequest(BaseModel):
    session_id: str
    question: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
    document_id: str | None = None


class MessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    role: str
    content: str
    intent: str | None = None
    rewritten_question: str | None = None
    references: list[ReferenceItem] = Field(default_factory=list)
    trace_summary: TraceSummary | None = None
    retrieval_trace: dict[str, Any] | None = None
    created_at: datetime

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict

from backend.app.schemas.chat import MessageResponse
from backend.app.schemas.common import DocumentDigest


class SessionCreateRequest(BaseModel):
    title: str | None = None
    active_document_id: str | None = None
    is_pinned: bool = False


class SessionUpdateRequest(BaseModel):
    title: str | None = None
    active_document_id: str | None = None
    is_pinned: bool | None = None


class SessionSummaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    title: str
    session_summary: str | None = None
    is_pinned: bool
    message_count: int
    active_document_id: str | None = None
    active_document: DocumentDigest | None = None
    created_at: datetime
    updated_at: datetime


class SessionDetailResponse(SessionSummaryResponse):
    messages: list[MessageResponse]

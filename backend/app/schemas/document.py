from __future__ import annotations

from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field


class DocumentUpdateRequest(BaseModel):
    display_name: str | None = None


class DocumentIngestRequest(BaseModel):
    force_reingest: bool = True


class DocumentSummaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: str
    display_name: str
    file_name: str
    file_url: str
    parse_status: str
    total_pages: int | None = None
    metadata: dict[str, Any] = Field(default_factory=dict)
    created_at: datetime
    updated_at: datetime


class DocumentDetailResponse(DocumentSummaryResponse):
    storage_path: str
    file_size: int
    file_hash: str


class DocumentPreviewResponse(BaseModel):
    document_id: str
    default_page: int
    page_text: str


class DocumentIngestResponse(BaseModel):
    document_id: str
    status: str
    page_count: int
    parsed_page_count: int
    node_count: int
    chunk_size: int
    chunk_overlap: int
    vector_store: str

from __future__ import annotations

import json
from typing import Any

from backend.app.db.models import ChatMessage, ChatSession, Document
from backend.app.schemas.chat import MessageResponse
from backend.app.schemas.common import DocumentDigest, ReferenceItem, TraceSummary
from backend.app.schemas.document import DocumentDetailResponse, DocumentSummaryResponse
from backend.app.schemas.session import SessionDetailResponse, SessionSummaryResponse


def parse_json_object(raw_value: str | None) -> dict[str, Any]:
    if not raw_value:
        return {}
    try:
        parsed = json.loads(raw_value)
    except json.JSONDecodeError:
        return {}
    return parsed if isinstance(parsed, dict) else {}


def parse_json_list(raw_value: str | None) -> list[Any]:
    if not raw_value:
        return []
    try:
        parsed = json.loads(raw_value)
    except json.JSONDecodeError:
        return []
    return parsed if isinstance(parsed, list) else []


def build_document_digest(document: Document | None) -> DocumentDigest | None:
    if document is None:
        return None
    return DocumentDigest(
        id=document.id,
        display_name=document.display_name,
        file_name=document.file_name,
        file_url=document.file_url,
        parse_status=document.parse_status,
    )


def build_document_summary(document: Document) -> DocumentSummaryResponse:
    return DocumentSummaryResponse(
        id=document.id,
        display_name=document.display_name,
        file_name=document.file_name,
        file_url=document.file_url,
        parse_status=document.parse_status,
        total_pages=document.total_pages,
        metadata=parse_json_object(document.metadata_json),
        created_at=document.created_at,
        updated_at=document.updated_at,
    )


def build_document_detail(document: Document) -> DocumentDetailResponse:
    return DocumentDetailResponse(
        **build_document_summary(document).model_dump(),
        storage_path=document.storage_path,
        file_size=document.file_size,
        file_hash=document.file_hash,
    )


def build_reference_item(
    *,
    chunk_id: str,
    chunk_type: str,
    doc_id: str,
    doc_name: str,
    file_url: str,
    pages: list[int],
    default_page: int,
    preview_text: str,
    score: float | None = None,
) -> ReferenceItem:
    return ReferenceItem(
        chunk_id=chunk_id,
        chunk_type=chunk_type,
        doc_id=doc_id,
        doc_name=doc_name,
        file_url=file_url,
        pages=pages,
        default_page=default_page,
        score=score,
        preview_text=preview_text,
    )


def build_trace_summary(
    raw_trace: dict[str, Any],
    *,
    intent: str | None = None,
    rewritten_question: str | None = None,
    references: list[ReferenceItem] | None = None,
) -> TraceSummary | None:
    if not raw_trace:
        return None
    references = references or []
    return TraceSummary(
        intent=intent or str(raw_trace.get("intent") or ""),
        rewritten_question=rewritten_question or str(raw_trace.get("rewritten_question") or ""),
        hit_count=int(raw_trace.get("retrieved_count") or len(references)),
        top_score=(float(raw_trace["top_score"]) if raw_trace.get("top_score") is not None else None),
        duration_ms=int(raw_trace.get("duration_ms") or 0),
        grounded=bool(raw_trace.get("grounded")),
    )


def build_message_response(message: ChatMessage) -> MessageResponse:
    references = [ReferenceItem.model_validate(item) for item in parse_json_list(message.references_json)]
    retrieval_trace = parse_json_object(message.retrieval_trace_json)
    return MessageResponse(
        id=message.id,
        role=message.role,
        content=message.content,
        intent=message.intent,
        rewritten_question=message.rewritten_question,
        references=references,
        trace_summary=build_trace_summary(
            retrieval_trace,
            intent=message.intent,
            rewritten_question=message.rewritten_question,
            references=references,
        ),
        retrieval_trace=retrieval_trace or None,
        created_at=message.created_at,
    )


def build_session_summary(session: ChatSession) -> SessionSummaryResponse:
    return SessionSummaryResponse(
        id=session.id,
        title=session.title,
        session_summary=session.session_summary,
        is_pinned=session.is_pinned,
        message_count=len(session.messages),
        active_document_id=session.active_document_id,
        active_document=build_document_digest(session.active_document),
        created_at=session.created_at,
        updated_at=session.updated_at,
    )


def build_session_detail(session: ChatSession) -> SessionDetailResponse:
    return SessionDetailResponse(
        **build_session_summary(session).model_dump(),
        messages=[build_message_response(item) for item in session.messages],
    )

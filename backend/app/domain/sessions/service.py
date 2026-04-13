from __future__ import annotations

from fastapi import HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from backend.app.db.models import ChatSession, Document
from backend.app.domain.documents.service import DocumentService
from backend.app.schemas.session import (
    SessionCreateRequest,
    SessionDetailResponse,
    SessionSummaryResponse,
    SessionUpdateRequest,
)
from backend.app.serializers.presenters import build_session_detail, build_session_summary

DEFAULT_SESSION_TITLE = "新建会话"


class SessionService:
    def __init__(self, db: Session) -> None:
        self.db = db

    def list_sessions(self, search: str | None = None) -> list[SessionSummaryResponse]:
        statement = (
            select(ChatSession)
            .options(
                selectinload(ChatSession.messages),
                selectinload(ChatSession.active_document),
            )
            .order_by(ChatSession.is_pinned.desc(), ChatSession.updated_at.desc())
        )
        if search:
            statement = statement.where(ChatSession.title.ilike(f"%{search.strip()}%"))
        sessions = self.db.scalars(statement).all()
        return [build_session_summary(item) for item in sessions]

    def create_session(self, payload: SessionCreateRequest) -> SessionSummaryResponse:
        active_document_id = payload.active_document_id
        if active_document_id is None:
            preferred_document = DocumentService(self.db).get_preferred_document()
            active_document_id = preferred_document.id if preferred_document else None
        elif active_document_id:
            self._ensure_document_exists(active_document_id)

        session = ChatSession(
            title=(payload.title or DEFAULT_SESSION_TITLE).strip() or DEFAULT_SESSION_TITLE,
            active_document_id=active_document_id,
            is_pinned=payload.is_pinned,
        )
        self.db.add(session)
        self.db.commit()
        self.db.refresh(session, attribute_names=["active_document", "messages"])
        return build_session_summary(session)

    def get_session_detail(self, session_id: str) -> SessionDetailResponse | None:
        session = self._get_loaded_session(session_id)
        if session is None:
            return None
        return build_session_detail(session)

    def update_session(self, session_id: str, payload: SessionUpdateRequest) -> SessionDetailResponse | None:
        session = self._get_loaded_session(session_id)
        if session is None:
            return None

        if "title" in payload.model_fields_set and payload.title is not None:
            session.title = payload.title.strip() or session.title
        if "is_pinned" in payload.model_fields_set and payload.is_pinned is not None:
            session.is_pinned = payload.is_pinned
        if "active_document_id" in payload.model_fields_set:
            if payload.active_document_id:
                self._ensure_document_exists(payload.active_document_id)
            session.active_document_id = payload.active_document_id

        self.db.commit()
        refreshed = self._get_loaded_session(session_id)
        return build_session_detail(refreshed) if refreshed else None

    def delete_session(self, session_id: str) -> bool:
        session = self.db.get(ChatSession, session_id)
        if session is None:
            return False
        self.db.delete(session)
        self.db.commit()
        return True

    def clear_sessions(self) -> int:
        sessions = self.db.scalars(select(ChatSession)).all()
        deleted_count = len(sessions)
        for session in sessions:
            self.db.delete(session)
        self.db.commit()
        return deleted_count

    def _get_loaded_session(self, session_id: str) -> ChatSession | None:
        return self.db.scalar(
            select(ChatSession)
            .where(ChatSession.id == session_id)
            .options(
                selectinload(ChatSession.active_document),
                selectinload(ChatSession.messages),
            )
        )

    def _ensure_document_exists(self, document_id: str) -> Document:
        document = self.db.get(Document, document_id)
        if document is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
        return document

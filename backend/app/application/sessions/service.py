from __future__ import annotations

from sqlalchemy.orm import Session

from backend.app.core.errors import NotFoundError
from backend.app.domain.documents.ports import DocumentRepositoryPort
from backend.app.infrastructure.db.chat_adapters import SqlAlchemyDocumentRepository
from backend.app.infrastructure.db.models import ChatSession
from backend.app.infrastructure.db.repositories.unit_of_work import SqlAlchemyUnitOfWork
from backend.app.schemas.session import (
    SessionCreateRequest,
    SessionDetailResponse,
    SessionSummaryResponse,
    SessionUpdateRequest,
)
from backend.app.serializers.presenters import build_session_detail, build_session_summary

DEFAULT_SESSION_TITLE = "新建会话"


class SessionService:
    def __init__(self, db: Session, documents: DocumentRepositoryPort | None = None) -> None:
        self.uow = SqlAlchemyUnitOfWork(db)
        self.documents = documents or SqlAlchemyDocumentRepository(db)

    def list_sessions(self, search: str | None = None) -> list[SessionSummaryResponse]:
        sessions = self.uow.sessions.list_sessions(search)
        return [build_session_summary(item) for item in sessions]

    def create_session(self, payload: SessionCreateRequest) -> SessionSummaryResponse:
        active_document_id = payload.active_document_id
        if active_document_id is None:
            preferred_document = self.documents.get_preferred()
            active_document_id = preferred_document.id if preferred_document else None
        elif active_document_id:
            self._ensure_document_exists(active_document_id)

        session = ChatSession(
            title=(payload.title or DEFAULT_SESSION_TITLE).strip() or DEFAULT_SESSION_TITLE,
            active_document_id=active_document_id,
            is_pinned=payload.is_pinned,
        )
        self.uow.sessions.add(session)
        self.uow.commit()
        self.uow.refresh(session, attribute_names=["active_document", "messages"])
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

        self.uow.commit()
        refreshed = self._get_loaded_session(session_id)
        return build_session_detail(refreshed) if refreshed else None

    def delete_session(self, session_id: str) -> bool:
        session = self.uow.sessions.get(session_id)
        if session is None:
            return False
        self.uow.sessions.delete(session)
        self.uow.commit()
        return True

    def clear_sessions(self) -> int:
        sessions = self.uow.sessions.list_all()
        deleted_count = len(sessions)
        for session in sessions:
            self.uow.sessions.delete(session)
        self.uow.commit()
        return deleted_count

    def _get_loaded_session(self, session_id: str) -> ChatSession | None:
        return self.uow.sessions.get_loaded(session_id)

    def _ensure_document_exists(self, document_id: str) -> None:
        if self.documents.get(document_id) is None:
            raise NotFoundError("Document not found")

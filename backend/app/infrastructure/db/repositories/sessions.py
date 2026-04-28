from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from backend.app.infrastructure.db.models import ChatSession


class SessionRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def list_sessions(self, search: str | None = None) -> list[ChatSession]:
        statement = (
            select(ChatSession)
            .options(selectinload(ChatSession.messages), selectinload(ChatSession.active_document))
            .order_by(ChatSession.is_pinned.desc(), ChatSession.updated_at.desc())
        )
        if search:
            statement = statement.where(ChatSession.title.ilike(f"%{search.strip()}%"))
        return list(self.db.scalars(statement).all())

    def get(self, session_id: str) -> ChatSession | None:
        return self.db.get(ChatSession, session_id)

    def get_loaded(self, session_id: str) -> ChatSession | None:
        return self.db.scalar(
            select(ChatSession)
            .where(ChatSession.id == session_id)
            .options(
                selectinload(ChatSession.active_document),
                selectinload(ChatSession.messages),
            )
        )

    def add(self, session: ChatSession) -> None:
        self.db.add(session)

    def delete(self, session: ChatSession) -> None:
        self.db.delete(session)

    def list_all(self) -> list[ChatSession]:
        return list(self.db.scalars(select(ChatSession)).all())

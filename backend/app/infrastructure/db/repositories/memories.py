from __future__ import annotations

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.infrastructure.db.models import ConversationMemory


class MemoryRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def add(self, memory: ConversationMemory) -> None:
        self.db.add(memory)

    def list_for_session(self, session_id: str) -> list[ConversationMemory]:
        return list(
            self.db.scalars(
                select(ConversationMemory)
                .where(ConversationMemory.session_id == session_id)
                .order_by(ConversationMemory.created_at.desc())
            ).all()
        )

    def list_by_ids(self, memory_ids: list[str]) -> list[ConversationMemory]:
        if not memory_ids:
            return []
        return list(
            self.db.scalars(select(ConversationMemory).where(ConversationMemory.id.in_(memory_ids))).all()
        )

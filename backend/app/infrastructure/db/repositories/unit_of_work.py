from __future__ import annotations

from sqlalchemy.orm import Session

from backend.app.infrastructure.db.repositories.documents import DocumentRepository
from backend.app.infrastructure.db.repositories.memories import MemoryRepository
from backend.app.infrastructure.db.repositories.messages import MessageRepository
from backend.app.infrastructure.db.repositories.sessions import SessionRepository


class SqlAlchemyUnitOfWork:
    def __init__(self, db: Session) -> None:
        self.db = db
        self.documents = DocumentRepository(db)
        self.sessions = SessionRepository(db)
        self.messages = MessageRepository(db)
        self.memories = MemoryRepository(db)

    def flush(self) -> None:
        self.db.flush()

    def commit(self) -> None:
        self.db.commit()

    def rollback(self) -> None:
        self.db.rollback()

    def refresh(self, instance: object, attribute_names: list[str] | None = None) -> None:
        if attribute_names is None:
            self.db.refresh(instance)
        else:
            self.db.refresh(instance, attribute_names=attribute_names)

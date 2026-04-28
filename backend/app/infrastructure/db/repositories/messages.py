from __future__ import annotations

from sqlalchemy.orm import Session

from backend.app.infrastructure.db.models import ChatMessage, QALog


class MessageRepository:
    def __init__(self, db: Session) -> None:
        self.db = db

    def add_message(self, message: ChatMessage) -> None:
        self.db.add(message)

    def add_qa_log(self, qa_log: QALog) -> None:
        self.db.add(qa_log)

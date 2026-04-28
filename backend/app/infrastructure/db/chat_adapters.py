from __future__ import annotations

import json
from datetime import datetime

from sqlalchemy.orm import Session

from backend.app.domain.chat.memory_rules import MemoryCandidate, MemoryRecordDraft
from backend.app.domain.chat.ports import ChatSessionRepositoryPort, ConversationMemoryRepositoryPort
from backend.app.domain.chat.types import ChatMessageSnapshot, SessionSnapshot
from backend.app.domain.documents.ports import DocumentRepositoryPort
from backend.app.domain.documents.types import DocumentSnapshot
from backend.app.infrastructure.db.models import ChatMessage, ConversationMemory, Document, QALog
from backend.app.infrastructure.db.repositories.documents import DocumentRepository
from backend.app.infrastructure.db.repositories.memories import MemoryRepository
from backend.app.infrastructure.db.repositories.messages import MessageRepository
from backend.app.infrastructure.db.repositories.sessions import SessionRepository


def _document_to_snapshot(document: Document | None) -> DocumentSnapshot | None:
    if document is None:
        return None
    return DocumentSnapshot(
        id=document.id,
        display_name=document.display_name,
        file_name=document.file_name,
        storage_path=document.storage_path,
        file_url=document.file_url,
        total_pages=document.total_pages,
        file_hash=document.file_hash,
        parse_status=document.parse_status,
        metadata_json=document.metadata_json,
    )


def _message_to_snapshot(message: ChatMessage) -> ChatMessageSnapshot:
    return ChatMessageSnapshot(
        id=message.id,
        session_id=message.session_id,
        role=message.role,
        content=message.content,
        intent=message.intent,
        rewritten_question=message.rewritten_question,
        references_json=message.references_json,
        retrieval_trace_json=message.retrieval_trace_json,
        created_at=message.created_at,
    )


def _session_to_snapshot(session) -> SessionSnapshot:
    return SessionSnapshot(
        id=session.id,
        title=session.title,
        active_document_id=session.active_document_id,
        active_document=_document_to_snapshot(session.active_document),
        messages=[_message_to_snapshot(item) for item in session.messages],
        is_pinned=session.is_pinned,
    )


def _parse_json_list(raw_value: str | None) -> list:
    if not raw_value:
        return []
    try:
        value = json.loads(raw_value)
    except json.JSONDecodeError:
        return []
    return value if isinstance(value, list) else []


def _memory_to_candidate(memory: ConversationMemory) -> MemoryCandidate:
    embedding_vector = []
    try:
        parsed = json.loads(memory.embedding_json or "[]")
        if isinstance(parsed, list):
            embedding_vector = [float(item) for item in parsed]
    except json.JSONDecodeError:
        embedding_vector = []

    return MemoryCandidate(
        id=memory.id,
        document_id=memory.document_id,
        topic_label=memory.topic_label,
        summary=memory.answer_summary,
        original_question=memory.original_question,
        rewritten_question=memory.rewritten_question,
        cited_chunk_ids=[str(item) for item in _parse_json_list(memory.cited_chunk_ids_json)],
        cited_pages=[int(item) for item in _parse_json_list(memory.cited_pages_json)],
        importance_score=memory.importance_score,
        embedding_text=memory.embedding_text,
        embedding_vector=embedding_vector,
        created_at=memory.created_at,
    )


class SqlAlchemyDocumentRepository(DocumentRepositoryPort):
    def __init__(self, db: Session) -> None:
        self.repository = DocumentRepository(db)

    def get(self, document_id: str) -> DocumentSnapshot | None:
        return _document_to_snapshot(self.repository.get(document_id))

    def get_preferred(self) -> DocumentSnapshot | None:
        return _document_to_snapshot(self.repository.get_preferred())


class SqlAlchemyChatSessionRepository(ChatSessionRepositoryPort):
    def __init__(self, db: Session) -> None:
        self.db = db
        self.sessions = SessionRepository(db)
        self.messages = MessageRepository(db)

    def get_loaded(self, session_id: str) -> SessionSnapshot | None:
        session = self.sessions.get_loaded(session_id)
        if session is None:
            return None
        return _session_to_snapshot(session)

    def set_active_document(self, session_id: str, document: DocumentSnapshot) -> SessionSnapshot:
        session = self.sessions.get_loaded(session_id)
        if session is None:
            raise ValueError("Session not found")
        session.active_document_id = document.id
        self.db.commit()
        self.db.refresh(session, attribute_names=["active_document", "messages"])
        return _session_to_snapshot(session)

    def create_user_message(self, session_id: str, content: str) -> ChatMessageSnapshot:
        message = ChatMessage(session_id=session_id, role="user", content=content)
        self.messages.add_message(message)
        self.db.commit()
        self.db.refresh(message)
        return _message_to_snapshot(message)

    def create_assistant_message(
        self,
        session_id: str,
        *,
        content: str,
        intent: str,
        rewritten_question: str,
        references_json: str,
        retrieval_trace_json: str,
    ) -> ChatMessageSnapshot:
        message = ChatMessage(
            session_id=session_id,
            role="assistant",
            content=content,
            intent=intent,
            rewritten_question=rewritten_question,
            references_json=references_json,
            retrieval_trace_json=retrieval_trace_json,
        )
        self.messages.add_message(message)
        self.db.commit()
        self.db.refresh(message)
        return _message_to_snapshot(message)

    def create_qa_log(self, payload: dict[str, object]) -> None:
        qa_log = QALog(
            session_id=str(payload["session_id"]),
            message_id=str(payload["message_id"]),
            question=str(payload["question"]),
            rewritten_question=str(payload["rewritten_question"]),
            answer=str(payload["answer"]),
            retrieved_chunk_ids=str(payload["retrieved_chunk_ids"]),
            reference_payload=str(payload["reference_payload"]),
            retrieval_trace=str(payload["retrieval_trace"]),
            model_name=(str(payload["model_name"]) if payload.get("model_name") is not None else None),
            latency_ms=(int(payload["latency_ms"]) if payload.get("latency_ms") is not None else None),
        )
        self.messages.add_qa_log(qa_log)
        self.db.commit()


class SqlAlchemyConversationMemoryRepository(ConversationMemoryRepositoryPort):
    def __init__(self, db: Session) -> None:
        self.db = db
        self.repository = MemoryRepository(db)

    def list_for_session(self, session_id: str) -> list[MemoryCandidate]:
        return [_memory_to_candidate(item) for item in self.repository.list_for_session(session_id)]

    def save(self, draft: MemoryRecordDraft) -> MemoryCandidate | None:
        memory = ConversationMemory(
            session_id=draft.session_id,
            document_id=draft.document_id,
            user_message_id=draft.user_message_id,
            assistant_message_id=draft.assistant_message_id,
            query_type=draft.query_type,
            original_question=draft.original_question,
            rewritten_question=draft.rewritten_question,
            answer_summary=draft.answer_summary,
            topic_label=draft.topic_label,
            knowledge_tags_json=json.dumps(draft.knowledge_tags, ensure_ascii=False),
            cited_chunk_ids_json=json.dumps(draft.cited_chunk_ids, ensure_ascii=False),
            cited_pages_json=json.dumps(draft.cited_pages, ensure_ascii=False),
            importance_score=draft.importance_score,
            embedding_text=draft.embedding_text,
            embedding_json=json.dumps(draft.embedding_vector, ensure_ascii=False),
            embedding_model=draft.embedding_model,
        )
        self.repository.add(memory)
        self.db.commit()
        self.db.refresh(memory)
        return _memory_to_candidate(memory)

    def mark_used(self, memory_ids: list[str]) -> None:
        if not memory_ids:
            return
        rows = self.repository.list_by_ids(memory_ids)
        now = datetime.now()
        for row in rows:
            row.use_count += 1
            row.last_used_at = now
        self.db.commit()

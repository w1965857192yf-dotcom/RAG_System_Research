from __future__ import annotations

import json

from backend.app.infrastructure.db.models import ChatSession, ConversationMemory, Document
from backend.app.infrastructure.db.repositories.unit_of_work import SqlAlchemyUnitOfWork


def build_document(name: str = "Repository PDF") -> Document:
    return Document(
        display_name=name,
        file_name="repo.pdf",
        storage_path="D:/tmp/repo.pdf",
        file_url="/api/documents/doc_repo/content",
        file_size=0,
        total_pages=1,
        file_hash="hash",
        parse_status="ingested",
        metadata_json=json.dumps({"source": "test"}, ensure_ascii=False),
    )


def test_document_repository_persists_and_lists_documents(client) -> None:
    _, session_factory = client

    with session_factory() as db:
        uow = SqlAlchemyUnitOfWork(db)
        document = build_document()
        uow.documents.add(document)
        uow.commit()

    with session_factory() as db:
        documents = SqlAlchemyUnitOfWork(db).documents.list_documents()

        assert [item.display_name for item in documents] == ["Repository PDF"]


def test_unit_of_work_rollback_discards_uncommitted_document(client) -> None:
    _, session_factory = client

    with session_factory() as db:
        uow = SqlAlchemyUnitOfWork(db)
        document = build_document("Rolled Back PDF")
        uow.documents.add(document)
        uow.flush()
        uow.rollback()

    with session_factory() as db:
        documents = SqlAlchemyUnitOfWork(db).documents.list_documents()

        assert documents == []


def test_memory_repository_lists_session_memories(client) -> None:
    _, session_factory = client

    with session_factory() as db:
        uow = SqlAlchemyUnitOfWork(db)
        session = ChatSession()
        db.add(session)
        db.flush()
        memory = ConversationMemory(
            session_id=session.id,
            document_id=None,
            user_message_id="user-1",
            assistant_message_id="assistant-1",
            query_type="doc_qa",
            original_question="question",
            rewritten_question="question",
            answer_summary="answer",
            topic_label="topic",
            knowledge_tags_json="[]",
            cited_chunk_ids_json="[]",
            cited_pages_json="[]",
            importance_score=0.7,
            embedding_text="topic answer",
            embedding_json="[0.1]",
            embedding_model="test",
        )
        uow.memories.add(memory)
        uow.commit()
        session_id = session.id

    with session_factory() as db:
        memories = SqlAlchemyUnitOfWork(db).memories.list_for_session(session_id)

        assert len(memories) == 1
        assert memories[0].topic_label == "topic"

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import replace
from datetime import datetime, timezone

from backend.app.application.chat.query_planner import QueryPlanner
from backend.app.application.chat.question_rewriter import QuestionRewriter
from backend.app.application.chat.stream_chat import ChatStreamEvent, StreamChatUseCase
from backend.app.domain.chat.memory_rules import MemoryCandidate, MemoryRecordDraft
from backend.app.domain.chat.types import ChatMessageSnapshot, SessionSnapshot
from backend.app.domain.documents.types import DocumentSnapshot
from backend.app.domain.retrieval.contracts import Reference, RetrievalResult, RetrievedChunk


def _document(*, document_id: str = "doc-1", display_name: str = "Architecture PDF") -> DocumentSnapshot:
    return DocumentSnapshot(
        id=document_id,
        display_name=display_name,
        file_name=f"{display_name}.pdf",
        storage_path="/tmp/reference.pdf",
        file_url=f"/api/documents/{document_id}/content",
        total_pages=3,
        file_hash="hash",
        parse_status="ingested",
        metadata_json="{}",
    )


def _session(*, session_id: str = "session-1", document: DocumentSnapshot | None = None) -> SessionSnapshot:
    return SessionSnapshot(
        id=session_id,
        title="Session",
        active_document_id=document.id if document else None,
        active_document=document,
        messages=[],
        is_pinned=False,
    )


def _memory(
    *,
    memory_id: str,
    topic_label: str,
    embedding_vector: list[float],
    document_id: str = "doc-1",
) -> MemoryCandidate:
    now = datetime(2026, 1, 1, tzinfo=timezone.utc)
    return MemoryCandidate(
        id=memory_id,
        document_id=document_id,
        topic_label=topic_label,
        summary=f"Summary about {topic_label}",
        original_question=f"What does the document say about {topic_label}?",
        rewritten_question=f"What does the document say about {topic_label}?",
        cited_chunk_ids=[f"chunk-{memory_id}"],
        cited_pages=[1],
        importance_score=0.7,
        embedding_text=topic_label,
        embedding_vector=embedding_vector,
        created_at=now,
    )


class FakeChatModel:
    def __init__(
        self,
        *,
        complete_response: str | None = None,
        stream_chunks: list[str] | None = None,
        stream_error: Exception | None = None,
    ) -> None:
        self.complete_response = complete_response
        self.stream_chunks = stream_chunks or []
        self.stream_error = stream_error
        self.complete_calls: list[tuple[str, str, dict[str, object]]] = []
        self.stream_calls: list[tuple[str, str, dict[str, object]]] = []

    @property
    def enabled(self) -> bool:
        return True

    def complete(self, system_prompt: str, human_prompt: str, variables: dict[str, object]) -> str | None:
        self.complete_calls.append((system_prompt, human_prompt, variables))
        return self.complete_response

    def stream(self, system_prompt: str, human_prompt: str, variables: dict[str, object]) -> Iterator[str]:
        self.stream_calls.append((system_prompt, human_prompt, variables))
        if self.stream_error is not None:
            raise self.stream_error
        return iter(self.stream_chunks)


class FakeEmbeddingPort:
    backend_name = "fake"

    def embed_text(self, text: str) -> list[float]:
        return self.embed_texts([text])[0]

    def embed_texts(self, texts) -> list[list[float]]:
        vectors: list[list[float]] = []
        for text in texts:
            normalized = text.lower()
            vectors.append(
                [
                    1.0 if "vue" in normalized or "frontend" in normalized else 0.0,
                    1.0 if "backend" in normalized or "pipeline" in normalized else 0.0,
                    1.0 if "advantage" in normalized or "优点" in normalized else 0.0,
                ]
            )
        return vectors

    @staticmethod
    def cosine_similarity(left: list[float], right: list[float]) -> float:
        if not left or not right or len(left) != len(right):
            return 0.0
        numerator = sum(a * b for a, b in zip(left, right, strict=True))
        left_norm = sum(a * a for a in left) ** 0.5
        right_norm = sum(b * b for b in right) ** 0.5
        if left_norm == 0 or right_norm == 0:
            return 0.0
        return numerator / (left_norm * right_norm)


class FakeRetrievalPort:
    def __init__(self, result: RetrievalResult) -> None:
        self.result = result
        self.calls: list[tuple[str, str]] = []

    def retrieve(self, document_id: str, query: str) -> RetrievalResult:
        self.calls.append((document_id, query))
        return self.result


class FakeDocumentRepository:
    def __init__(self, documents: list[DocumentSnapshot]) -> None:
        self.documents = {document.id: document for document in documents}

    def get(self, document_id: str) -> DocumentSnapshot | None:
        return self.documents.get(document_id)

    def get_preferred(self) -> DocumentSnapshot | None:
        return next(iter(self.documents.values()), None)


class FakeChatSessionRepository:
    def __init__(self, session: SessionSnapshot) -> None:
        self.session = session
        self.messages: list[ChatMessageSnapshot] = []
        self.qa_logs: list[dict[str, object]] = []

    def get_loaded(self, session_id: str) -> SessionSnapshot | None:
        if session_id != self.session.id:
            return None
        return replace(self.session, messages=list(self.messages))

    def set_active_document(self, session_id: str, document: DocumentSnapshot) -> SessionSnapshot:
        assert session_id == self.session.id
        self.session = replace(self.session, active_document_id=document.id, active_document=document)
        return self.get_loaded(session_id)

    def create_user_message(self, session_id: str, content: str) -> ChatMessageSnapshot:
        message = ChatMessageSnapshot(
            id=f"user-{len(self.messages) + 1}",
            session_id=session_id,
            role="user",
            content=content,
        )
        self.messages.append(message)
        return message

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
        message = ChatMessageSnapshot(
            id=f"assistant-{len(self.messages) + 1}",
            session_id=session_id,
            role="assistant",
            content=content,
            intent=intent,
            rewritten_question=rewritten_question,
            references_json=references_json,
            retrieval_trace_json=retrieval_trace_json,
        )
        self.messages.append(message)
        return message

    def create_qa_log(self, payload: dict[str, object]) -> None:
        self.qa_logs.append(payload)


class FakeMemoryRepository:
    def __init__(self, memories: list[MemoryCandidate] | None = None) -> None:
        self.memories = memories or []
        self.saved: list[MemoryRecordDraft] = []
        self.marked_ids: list[str] = []

    def list_for_session(self, session_id: str) -> list[MemoryCandidate]:
        return list(self.memories)

    def save(self, draft: MemoryRecordDraft) -> MemoryCandidate | None:
        self.saved.append(draft)
        memory = MemoryCandidate(
            id=f"memory-{len(self.saved)}",
            document_id=draft.document_id,
            topic_label=draft.topic_label,
            summary=draft.answer_summary,
            original_question=draft.original_question,
            rewritten_question=draft.rewritten_question,
            cited_chunk_ids=draft.cited_chunk_ids,
            cited_pages=draft.cited_pages,
            importance_score=draft.importance_score,
            embedding_text=draft.embedding_text,
            embedding_vector=draft.embedding_vector,
            created_at=datetime.now(timezone.utc),
        )
        self.memories.insert(0, memory)
        return memory

    def mark_used(self, memory_ids: list[str]) -> None:
        self.marked_ids.extend(memory_ids)


def _build_use_case(
    *,
    session: SessionSnapshot,
    documents: list[DocumentSnapshot],
    memories: list[MemoryCandidate] | None = None,
    retrieval_result: RetrievalResult | None = None,
    complete_response: str | None = None,
    stream_chunks: list[str] | None = None,
    stream_error: Exception | None = None,
) -> tuple[StreamChatUseCase, FakeChatSessionRepository, FakeMemoryRepository, FakeRetrievalPort]:
    model = FakeChatModel(
        complete_response=complete_response,
        stream_chunks=stream_chunks,
        stream_error=stream_error,
    )
    embedding = FakeEmbeddingPort()
    memory_repository = FakeMemoryRepository(memories)
    retrieval = FakeRetrievalPort(retrieval_result or RetrievalResult())
    use_case = StreamChatUseCase(
        session_repository=FakeChatSessionRepository(session),
        document_repository=FakeDocumentRepository(documents),
        query_planner=QueryPlanner(model),
        question_rewriter=QuestionRewriter(model),
        retrieval_port=retrieval,
        memory_repository=memory_repository,
        embedding_port=embedding,
        chat_model=model,
    )
    return use_case, use_case.session_repository, memory_repository, retrieval


def _delta_text(events: list[ChatStreamEvent]) -> str:
    return "".join(str(event.payload["content"]) for event in events if event.event == "delta")


def test_stream_chat_direct_answer_skips_retrieval_for_smalltalk() -> None:
    document = _document()
    use_case, session_repository, memory_repository, retrieval = _build_use_case(
        session=_session(document=document),
        documents=[document],
    )

    events = list(use_case.build_stream(session_id="session-1", question="hello", document_id=document.id))

    assert events[0].event == "meta"
    assert events[0].payload["intent"] == "Direct_Answer"
    assert events[-1].event == "end"
    assert retrieval.calls == []
    assert memory_repository.saved == []
    assert session_repository.qa_logs
    assert _delta_text(events)


def test_stream_chat_returns_missing_document_fallback_without_retrieval() -> None:
    use_case, _, _, retrieval = _build_use_case(
        session=_session(document=None),
        documents=[],
    )

    events = list(use_case.build_stream(session_id="session-1", question="Which page explains the framework?"))

    assert events[0].payload["intent"] == "RAG_Search"
    assert retrieval.calls == []
    assert events[-1].payload["retrieval_trace"]["strategy"] == "missing_document"
    assert _delta_text(events)


def test_stream_chat_returns_clarification_for_ambiguous_memory() -> None:
    document = _document()
    use_case, _, _, retrieval = _build_use_case(
        session=_session(document=document),
        documents=[document],
        memories=[
            _memory(memory_id="1", topic_label="frontend framework", embedding_vector=[1.0, 0.0, 1.0]),
            _memory(memory_id="2", topic_label="backend retrieval pipeline", embedding_vector=[0.0, 1.0, 1.0]),
        ],
    )

    events = list(use_case.build_stream(session_id="session-1", question="它有什么优点？", document_id=document.id))

    assert retrieval.calls == []
    assert events[-1].payload["retrieval_trace"]["memory_ambiguous"] is True
    assert "指的是" in _delta_text(events)


def test_stream_chat_returns_no_evidence_fallback_when_retrieval_is_empty() -> None:
    document = _document()
    use_case, _, _, retrieval = _build_use_case(
        session=_session(document=document),
        documents=[document],
        retrieval_result=RetrievalResult(references=[], chunks=[], trace={"strategy": "vector_store_unavailable"}),
    )

    events = list(
        use_case.build_stream(
            session_id="session-1",
            question="Which page mentions the database index?",
            document_id=document.id,
        )
    )

    assert retrieval.calls == [(document.id, "Which page mentions the database index?")]
    assert events[-1].payload["retrieval_trace"]["strategy"] == "vector_store_unavailable"
    assert _delta_text(events)


def test_stream_chat_saves_memory_and_marks_selected_memory_when_grounded() -> None:
    document = _document()
    reference = Reference(
        chunk_id="chunk-1",
        chunk_type="page",
        doc_id=document.id,
        doc_name=document.display_name,
        file_url=document.file_url,
        pages=[1],
        default_page=1,
        preview_text="Vue Vite framework advantages include fast startup.",
        score=0.9,
    )
    chunk = RetrievedChunk(
        chunk_id="chunk-1",
        doc_id=document.id,
        doc_name=document.display_name,
        chunk_type="page",
        file_url=document.file_url,
        pages=[1],
        default_page=1,
        text="Vue Vite framework advantages include fast startup.",
        score=0.9,
        preview_text="Vue Vite framework advantages include fast startup.",
    )
    use_case, _, memory_repository, retrieval = _build_use_case(
        session=_session(document=document),
        documents=[document],
        memories=[_memory(memory_id="seed", topic_label="Vue Vite framework", embedding_vector=[1.0, 0.0, 1.0])],
        retrieval_result=RetrievalResult(
            references=[reference],
            chunks=[chunk],
            trace={"strategy": "dense_qdrant", "retrieved_count": 1, "top_score": 0.9},
        ),
        stream_chunks=["答", "案"],
    )

    events = list(use_case.build_stream(session_id="session-1", question="What advantages does it mention?", document_id=document.id))

    assert retrieval.calls
    assert "Vue Vite framework" in retrieval.calls[0][1]
    assert events[0].payload["rewritten_question"].startswith("关于Vue Vite framework")
    assert events[-1].payload["retrieval_trace"]["grounded"] is True
    assert memory_repository.saved
    assert memory_repository.marked_ids
    assert _delta_text(events) == "答案"
def test_stream_chat_emits_error_event_and_saves_failed_assistant_when_model_stream_fails() -> None:
    document = _document()
    reference = Reference(
        chunk_id="chunk-1",
        chunk_type="page",
        doc_id=document.id,
        doc_name=document.display_name,
        file_url=document.file_url,
        pages=[1],
        default_page=1,
        preview_text="Vue Vite framework advantages include fast startup.",
        score=0.9,
    )
    chunk = RetrievedChunk(
        chunk_id="chunk-1",
        doc_id=document.id,
        doc_name=document.display_name,
        chunk_type="page",
        file_url=document.file_url,
        pages=[1],
        default_page=1,
        text="Vue Vite framework advantages include fast startup.",
        score=0.9,
        preview_text="Vue Vite framework advantages include fast startup.",
    )
    use_case, session_repository, memory_repository, _ = _build_use_case(
        session=_session(document=document),
        documents=[document],
        retrieval_result=RetrievalResult(
            references=[reference],
            chunks=[chunk],
            trace={"strategy": "dense_qdrant", "retrieved_count": 1, "top_score": 0.9},
        ),
        stream_error=RuntimeError("model stream boom"),
    )

    events = list(
        use_case.build_stream(
            session_id="session-1",
            question="Which page explains Vue Vite framework?",
            document_id=document.id,
        )
    )

    assert [event.event for event in events] == ["meta", "references", "error"]
    error_payload = events[-1].payload
    assert error_payload["assistant_message_id"] == "assistant-2"
    assert error_payload["message"]
    assert error_payload["error_type"] == "RuntimeError"
    assistant_messages = [message for message in session_repository.messages if message.role == "assistant"]
    assert len(assistant_messages) == 1
    assert assistant_messages[0].content == error_payload["message"]
    assert '"strategy": "stream_error"' in assistant_messages[0].retrieval_trace_json
    assert memory_repository.saved == []

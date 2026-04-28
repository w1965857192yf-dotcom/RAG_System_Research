from __future__ import annotations

from collections.abc import Iterator
from typing import Any, Protocol

from backend.app.domain.chat.memory_rules import MemoryCandidate, MemoryRecordDraft
from backend.app.domain.chat.types import ChatMessageSnapshot, SessionSnapshot
from backend.app.domain.documents.types import DocumentSnapshot
from backend.app.domain.retrieval.contracts import RetrievalResult


class ChatModelPort(Protocol):
    @property
    def enabled(self) -> bool:
        ...

    def complete(self, system_prompt: str, human_prompt: str, variables: dict[str, Any]) -> str | None:
        ...

    def stream(self, system_prompt: str, human_prompt: str, variables: dict[str, Any]) -> Iterator[str]:
        ...


class EmbeddingPort(Protocol):
    @property
    def backend_name(self) -> str:
        ...

    def embed_text(self, text: str) -> list[float]:
        ...

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        ...

    def cosine_similarity(self, left: list[float], right: list[float]) -> float:
        ...


class RetrievalPort(Protocol):
    def retrieve(self, document_id: str, query: str) -> RetrievalResult:
        ...


class ConversationMemoryRepositoryPort(Protocol):
    def list_for_session(self, session_id: str) -> list[MemoryCandidate]:
        ...

    def save(self, draft: MemoryRecordDraft) -> MemoryCandidate | None:
        ...

    def mark_used(self, memory_ids: list[str]) -> None:
        ...


class ChatSessionRepositoryPort(Protocol):
    def get_loaded(self, session_id: str) -> SessionSnapshot | None:
        ...

    def set_active_document(self, session_id: str, document: DocumentSnapshot) -> SessionSnapshot:
        ...

    def create_user_message(self, session_id: str, content: str) -> ChatMessageSnapshot:
        ...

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
        ...

    def create_qa_log(self, payload: dict[str, object]) -> None:
        ...

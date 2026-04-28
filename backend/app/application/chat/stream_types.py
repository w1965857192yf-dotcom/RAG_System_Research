from __future__ import annotations

from dataclasses import dataclass

from backend.app.domain.chat.planning import QueryPlan
from backend.app.domain.retrieval.contracts import Reference


@dataclass(slots=True)
class ModelPrompt:
    system_prompt: str
    human_prompt: str
    variables: dict[str, object]


@dataclass(slots=True)
class PreparedQuery:
    intent: str
    query_plan: QueryPlan
    rewritten_question: str
    document_id: str | None
    references: list[Reference]
    retrieval_trace: dict[str, object]
    answer_prompt: ModelPrompt | None
    fallback_answer: str


@dataclass(slots=True)
class ChatStreamEvent:
    event: str
    payload: dict[str, object]

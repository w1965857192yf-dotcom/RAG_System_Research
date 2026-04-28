from __future__ import annotations

from backend.app.domain.chat.memory_rules import MemoryCandidate
from backend.app.domain.chat.planning import QueryPlan
from backend.app.domain.chat.ports import ChatModelPort
from backend.app.domain.chat.types import ChatMessageSnapshot
from backend.app.domain.documents.types import DocumentSnapshot

QUESTION_REWRITE_PROMPT = """Rewrite the latest user question into a standalone Chinese search question.
Use only the selected memory cards and, if provided, one immediate previous turn for resolving references.
Do not answer the question. Do not introduce facts not present in memory cards."""


class QuestionRewriter:
    def __init__(self, model_provider: ChatModelPort) -> None:
        self.model_provider = model_provider

    def rewrite(
        self,
        *,
        question: str,
        plan: QueryPlan,
        selected_memories: list[MemoryCandidate],
        latest_turn: list[ChatMessageSnapshot],
        document: DocumentSnapshot | None,
    ) -> str:
        if not plan.needs_rewrite:
            return question

        if self.model_provider.enabled and selected_memories:
            response = self.model_provider.complete(
                QUESTION_REWRITE_PROMPT,
                "Current document: {document_name}\nSelected memories:\n{memories}\nImmediate turn:\n{latest_turn}\nCurrent question: {question}",
                {
                    "document_name": document.display_name if document else "",
                    "memories": self._format_memories(selected_memories),
                    "latest_turn": self._format_latest_turn(latest_turn),
                    "question": question,
                },
            )
            if response:
                return response

        if selected_memories:
            top_memory = selected_memories[0]
            return f"关于{top_memory.topic_label}，{question}"

        if latest_turn:
            previous = "；".join(f"{message.role}: {message.content}" for message in latest_turn[-2:])
            return f"{previous}；当前问题：{question}"

        return question

    @staticmethod
    def _format_memories(memories: list[MemoryCandidate]) -> str:
        lines = []
        for memory in memories:
            pages = ", ".join(str(page) for page in memory.cited_pages)
            lines.append(
                f"- id={memory.id}; topic={memory.topic_label}; pages={pages}; "
                f"question={memory.rewritten_question}; summary={memory.summary}"
            )
        return "\n".join(lines)

    @staticmethod
    def _format_latest_turn(messages: list[ChatMessageSnapshot]) -> str:
        return "\n".join(f"{message.role}: {message.content}" for message in messages[-2:])

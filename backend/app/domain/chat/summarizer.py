from __future__ import annotations

from backend.app.db.models import ChatMessage
from backend.app.domain.chat.heuristics import is_small_talk_message
from backend.app.integrations.llm import ChatModelProvider

SESSION_SUMMARY_PROMPT = """Summarize the conversation for future turns in Chinese.
Keep it short and factual.
Include current topic, confirmed objects or terms, unresolved questions, and follow-up context.
Do not quote the full dialogue."""

QUESTION_REWRITE_PROMPT = """Rewrite the latest user question into a standalone Chinese question.
Preserve intent, add omitted subject/context when needed, and do not answer the question."""


class ConversationSummarizer:
    def __init__(self, model_provider: ChatModelProvider) -> None:
        self.model_provider = model_provider

    def summarize(self, messages: list[ChatMessage]) -> str:
        if not messages:
            return ""
        history = self._format_history(messages[-10:])
        response = self.model_provider.complete(
            SESSION_SUMMARY_PROMPT,
            "Conversation history:\n{history}",
            {"history": history},
        )
        if response:
            return response[:240]
        fallback = []
        for message in messages[-6:]:
            speaker = "用户" if message.role == "user" else "助手"
            fallback.append(f"{speaker}: {' '.join(message.content.split())[:50]}")
        return " | ".join(fallback)[:240]

    def rewrite_question(
        self,
        question: str,
        recent_messages: list[ChatMessage],
        session_summary: str | None,
    ) -> str:
        if not recent_messages or is_small_talk_message(question):
            return question
        response = self.model_provider.complete(
            QUESTION_REWRITE_PROMPT,
            "Conversation summary:\n{summary}\nRecent messages:\n{history}\nCurrent question: {question}",
            {
                "summary": session_summary or "",
                "history": self._format_history(recent_messages[-8:]),
                "question": question,
            },
        )
        if response:
            return response

        previous_user = next(
            (
                message.content
                for message in reversed(recent_messages)
                if message.role == "user" and message.content != question
            ),
            "",
        )
        if session_summary and previous_user:
            return f"{session_summary}；上一轮问题：{previous_user}；当前问题：{question}"
        if previous_user:
            return f"{previous_user}；当前问题：{question}"
        return question

    @staticmethod
    def _format_history(messages: list[ChatMessage]) -> str:
        lines = []
        for message in messages:
            speaker = "用户" if message.role == "user" else "助手"
            lines.append(f"{speaker}: {message.content}")
        return "\n".join(lines)

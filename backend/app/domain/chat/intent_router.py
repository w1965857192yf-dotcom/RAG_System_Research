from __future__ import annotations

from backend.app.domain.chat.heuristics import is_small_talk_message
from backend.app.integrations.llm import ChatModelProvider

INTENT_ROUTER_PROMPT = """You route messages for a PDF-grounded RAG system.
Return exactly one label: Direct_Answer or RAG_Search.
Use Direct_Answer for greetings, small talk, or workflow confirmations that do not require document evidence.
Use RAG_Search for document-grounded, explanatory, comparative, or follow-up questions that depend on the uploaded PDF."""


class IntentRouter:
    def __init__(self, model_provider: ChatModelProvider) -> None:
        self.model_provider = model_provider

    def route(self, question: str, rewritten_question: str, conversation_summary: str | None = None) -> str:
        if is_small_talk_message(question):
            return "Direct_Answer"

        response = self.model_provider.complete(
            INTENT_ROUTER_PROMPT,
            "Conversation summary:\n{conversation_summary}\nOriginal question: {question}\nRewritten question: {rewritten_question}",
            {
                "conversation_summary": conversation_summary or "",
                "question": question,
                "rewritten_question": rewritten_question,
            },
        )
        if response:
            if "RAG_Search" in response:
                return "RAG_Search"
            if "Direct_Answer" in response:
                return "Direct_Answer"

        return "RAG_Search"

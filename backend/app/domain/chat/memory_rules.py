from __future__ import annotations

import re
from dataclasses import dataclass
from datetime import datetime

from backend.app.domain.chat.planning import QueryPlan
from backend.app.domain.retrieval.contracts import Reference

SAVE_THRESHOLD = 0.45
MEMORY_SUMMARY_LIMIT = 160


@dataclass(slots=True)
class MemoryCandidate:
    id: str
    document_id: str | None
    topic_label: str
    summary: str
    original_question: str
    rewritten_question: str
    cited_chunk_ids: list[str]
    cited_pages: list[int]
    importance_score: float
    embedding_text: str
    embedding_vector: list[float]
    created_at: datetime


@dataclass(slots=True)
class PreparedMemoryRecord:
    document_id: str
    user_message_id: str
    assistant_message_id: str
    query_type: str
    original_question: str
    rewritten_question: str
    answer_summary: str
    topic_label: str
    cited_chunk_ids: list[str]
    cited_pages: list[int]
    importance_score: float
    embedding_text: str


@dataclass(slots=True)
class MemoryRecordDraft:
    session_id: str
    document_id: str
    user_message_id: str
    assistant_message_id: str
    query_type: str
    original_question: str
    rewritten_question: str
    answer_summary: str
    topic_label: str
    knowledge_tags: list[str]
    cited_chunk_ids: list[str]
    cited_pages: list[int]
    importance_score: float
    embedding_text: str
    embedding_vector: list[float]
    embedding_model: str


def prepare_memory_record(
    *,
    document_id: str | None,
    user_message_id: str,
    assistant_message_id: str,
    plan: QueryPlan,
    original_question: str,
    rewritten_question: str,
    answer: str,
    references: list[Reference],
) -> PreparedMemoryRecord | None:
    importance = _importance_score(plan, references)
    if importance < SAVE_THRESHOLD or not document_id or not references:
        return None

    answer_summary = _compact_text(answer, MEMORY_SUMMARY_LIMIT)
    topic_label = infer_topic_label(rewritten_question or original_question)
    cited_pages = sorted({page for reference in references for page in reference.pages})
    cited_chunk_ids = [reference.chunk_id for reference in references]
    embedding_text = build_embedding_text(
        topic_label=topic_label,
        original_question=original_question,
        rewritten_question=rewritten_question,
        answer_summary=answer_summary,
    )
    return PreparedMemoryRecord(
        document_id=document_id,
        user_message_id=user_message_id,
        assistant_message_id=assistant_message_id,
        query_type=plan.query_type,
        original_question=original_question,
        rewritten_question=rewritten_question,
        answer_summary=answer_summary,
        topic_label=topic_label,
        cited_chunk_ids=cited_chunk_ids,
        cited_pages=cited_pages,
        importance_score=importance,
        embedding_text=embedding_text,
    )


def build_embedding_text(
    *,
    topic_label: str,
    original_question: str,
    rewritten_question: str,
    answer_summary: str,
) -> str:
    return "\n".join(
        [
            f"Topic: {topic_label}",
            f"Original question: {original_question}",
            f"Rewritten question: {rewritten_question}",
            f"Answer summary: {answer_summary}",
        ]
    )


def infer_topic_label(text: str) -> str:
    cleaned = " ".join(text.strip().split())
    patterns = (
        r"(?:explains?|mentions?|describes?|about)\s+(?:the\s+)?(.+?)(?:\?|$)",
        r"文档中提到的(.+?)(?:是什么|有哪些|有什么|如何|\?|$)",
    )
    for pattern in patterns:
        match = re.search(pattern, cleaned, flags=re.IGNORECASE)
        if match:
            return _trim_topic(match.group(1))

    tokens = [
        token
        for token in re.findall(r"[\w\u4e00-\u9fff]+", cleaned)
        if token.lower()
        not in {
            "what",
            "which",
            "page",
            "does",
            "the",
            "document",
            "pdf",
            "say",
            "about",
            "is",
            "are",
            "文档",
            "什么",
            "哪个",
            "页面",
        }
    ]
    return _trim_topic(" ".join(tokens[:6]) or cleaned)


def _importance_score(plan: QueryPlan, references: list[Reference]) -> float:
    if plan.query_type in {"doc_qa", "followup_doc_qa"} and references:
        return 0.70
    return 0.0


def _trim_topic(text: str) -> str:
    topic = re.sub(r"^(the|a|an)\s+", "", text.strip(), flags=re.IGNORECASE)
    return topic.strip(" ?，。:：；;")[:80] or "当前主题"


def _compact_text(text: str, limit: int) -> str:
    return " ".join(text.split())[:limit]

from __future__ import annotations

from datetime import datetime, timezone

from backend.app.domain.chat.context_rules import select_memories
from backend.app.domain.chat.memory_rules import MemoryCandidate
from backend.app.domain.chat.planning import QueryPlan


def build_followup_plan() -> QueryPlan:
    return QueryPlan(
        query_type="followup_doc_qa",
        needs_memory=True,
        needs_rewrite=True,
        needs_doc_retrieval=True,
        confidence=0.9,
        reason="test follow-up",
    )


def add_memory(*, memory_id: str, topic_label: str, vector: list[float], document_id: str = "doc-1") -> MemoryCandidate:
    return MemoryCandidate(
        id=memory_id,
        document_id=document_id,
        topic_label=topic_label,
        summary=f"The answer is about {topic_label}.",
        original_question=f"What does the document say about {topic_label}?",
        rewritten_question=f"What does the document say about {topic_label}?",
        cited_chunk_ids=[f"chunk-{topic_label}"],
        cited_pages=[1],
        importance_score=0.7,
        embedding_text=topic_label,
        embedding_vector=vector,
        created_at=datetime.now(timezone.utc),
    )


def cosine_similarity(left: list[float], right: list[float]) -> float:
    if not left or not right or len(left) != len(right):
        return 0.0
    numerator = sum(a * b for a, b in zip(left, right, strict=True))
    left_norm = sum(a * a for a in left) ** 0.5
    right_norm = sum(b * b for b in right) ** 0.5
    if left_norm == 0 or right_norm == 0:
        return 0.0
    return numerator / (left_norm * right_norm)


def test_selector_returns_related_same_document_memory() -> None:
    selection = select_memories(
        question="What advantages does the Vue Vite framework have?",
        plan=build_followup_plan(),
        memories=[add_memory(memory_id="1", topic_label="Vue Vite framework", vector=[1.0, 0.0, 1.0])],
        query_vector=[1.0, 0.0, 1.0],
        document_id="doc-1",
        similarity_fn=cosine_similarity,
    )

    assert selection.ambiguous is False
    assert len(selection.selected_memories) == 1
    assert selection.selected_memories[0].topic_label == "Vue Vite framework"
    assert selection.trace["memory_hit_count"] == 1
    assert selection.trace["rewrite_used_memory"] is True


def test_selector_filters_unrelated_memory_for_independent_question() -> None:
    independent_plan = QueryPlan(
        query_type="doc_qa",
        needs_memory=False,
        needs_rewrite=False,
        needs_doc_retrieval=True,
        confidence=0.8,
        reason="independent question",
    )
    selection = select_memories(
        question="What does the PDF say about database indexes?",
        plan=independent_plan,
        memories=[add_memory(memory_id="1", topic_label="network protocol", vector=[0.0, 1.0, 0.0])],
        query_vector=None,
        document_id="doc-1",
        similarity_fn=cosine_similarity,
    )

    assert selection.selected_memories == []
    assert selection.trace["memory_hit_count"] == 0
    assert selection.trace["rewrite_used_memory"] is False


def test_selector_detects_ambiguous_followup_between_close_topics() -> None:
    selection = select_memories(
        question="它有什么优点？",
        plan=build_followup_plan(),
        memories=[
            add_memory(memory_id="1", topic_label="frontend framework", vector=[1.0, 0.0, 1.0]),
            add_memory(memory_id="2", topic_label="backend retrieval pipeline", vector=[0.0, 1.0, 1.0]),
        ],
        query_vector=[0.0, 0.0, 1.0],
        document_id="doc-1",
        similarity_fn=cosine_similarity,
    )

    assert selection.ambiguous is True
    assert selection.selected_memories == []
    assert selection.clarification_question
    assert "frontend framework" in selection.clarification_question
    assert "backend retrieval pipeline" in selection.clarification_question
    assert selection.trace["memory_ambiguous"] is True

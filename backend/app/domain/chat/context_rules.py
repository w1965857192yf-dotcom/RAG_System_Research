from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass

from backend.app.domain.chat.memory_rules import MemoryCandidate
from backend.app.domain.chat.planning import QueryPlan

MAX_SELECTED_MEMORIES = 4
NORMAL_THRESHOLD = 0.35
STRONG_FOLLOWUP_THRESHOLD = 0.25
CLARIFICATION_MARGIN = 0.08
TOTAL_CONTEXT_LIMIT = 800


@dataclass(slots=True)
class MemorySelectionResult:
    selected_memories: list[MemoryCandidate]
    trace: dict[str, object]
    ambiguous: bool = False
    clarification_question: str | None = None


@dataclass(slots=True)
class ScoredMemory:
    memory: MemoryCandidate
    score: float
    semantic_similarity: float
    same_document: float
    topic_continuity: float
    recency_score: float


def select_memories(
    *,
    question: str,
    plan: QueryPlan,
    memories: list[MemoryCandidate],
    query_vector: list[float] | None,
    document_id: str | None,
    similarity_fn: Callable[[list[float], list[float]], float],
) -> MemorySelectionResult:
    if not plan.needs_memory:
        return MemorySelectionResult([], _empty_trace("none"))

    if not memories or query_vector is None:
        return MemorySelectionResult([], _empty_trace("semantic_session_memory"))

    scored = [
        _score_memory(memory, rank, question, query_vector, document_id, similarity_fn)
        for rank, memory in enumerate(memories)
    ]
    threshold = STRONG_FOLLOWUP_THRESHOLD if plan.query_type == "followup_doc_qa" else NORMAL_THRESHOLD
    scored = [
        item
        for item in scored
        if item.score >= threshold and (plan.query_type != "followup_doc_qa" or item.same_document > 0)
    ]
    scored.sort(key=lambda item: item.score, reverse=True)

    if len(scored) >= 2 and _is_ambiguous(scored[0], scored[1]):
        trace = _empty_trace("semantic_session_memory")
        trace.update(
            {
                "memory_ambiguous": True,
                "ambiguous_memory_ids": [scored[0].memory.id, scored[1].memory.id],
                "ambiguous_topics": [scored[0].memory.topic_label, scored[1].memory.topic_label],
            }
        )
        return MemorySelectionResult(
            [],
            trace,
            ambiguous=True,
            clarification_question=f"你这里指的是“{scored[0].memory.topic_label}”，还是“{scored[1].memory.topic_label}”？",
        )

    selected = _apply_budget([item.memory for item in scored[:MAX_SELECTED_MEMORIES]])
    trace = {
        "context_strategy": "semantic_session_memory",
        "selected_memory_ids": [item.id for item in selected],
        "memory_hit_count": len(selected),
        "rewrite_used_memory": bool(selected),
        "memory_ambiguous": False,
        "memory_scores": {item.memory.id: round(item.score, 4) for item in scored[:MAX_SELECTED_MEMORIES]},
    }
    return MemorySelectionResult(selected, trace)


def _score_memory(
    memory: MemoryCandidate,
    rank: int,
    question: str,
    query_vector: list[float],
    document_id: str | None,
    similarity_fn: Callable[[list[float], list[float]], float],
) -> ScoredMemory:
    semantic = max(0.0, similarity_fn(query_vector, memory.embedding_vector))
    same_document = 1.0 if document_id and memory.document_id == document_id else 0.0
    topic = _token_overlap(question, f"{memory.topic_label} {memory.embedding_text}")
    recency = 1.0 / float(rank + 1)
    score = (
        0.50 * semantic
        + 0.20 * same_document
        + 0.15 * topic
        + 0.10 * recency
        + 0.05 * memory.importance_score
    )
    return ScoredMemory(
        memory=memory,
        score=score,
        semantic_similarity=semantic,
        same_document=same_document,
        topic_continuity=topic,
        recency_score=recency,
    )


def _empty_trace(strategy: str) -> dict[str, object]:
    return {
        "context_strategy": strategy,
        "selected_memory_ids": [],
        "memory_hit_count": 0,
        "rewrite_used_memory": False,
        "memory_ambiguous": False,
    }


def _token_overlap(left: str, right: str) -> float:
    left_tokens = _tokens(left)
    right_tokens = _tokens(right)
    if not left_tokens or not right_tokens:
        return 0.0
    return len(left_tokens & right_tokens) / len(left_tokens)


def _tokens(text: str) -> set[str]:
    return {token.lower() for token in re.findall(r"[\w\u4e00-\u9fff]+", text) if token.strip()}


def _is_ambiguous(left: ScoredMemory, right: ScoredMemory) -> bool:
    if left.memory.topic_label == right.memory.topic_label:
        return False
    return abs(left.score - right.score) < CLARIFICATION_MARGIN


def _apply_budget(cards: list[MemoryCandidate]) -> list[MemoryCandidate]:
    selected: list[MemoryCandidate] = []
    total = 0
    for card in cards:
        length = len(card.summary)
        if total + length > TOTAL_CONTEXT_LIMIT:
            break
        selected.append(card)
        total += length
    return selected

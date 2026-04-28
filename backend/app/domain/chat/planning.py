from __future__ import annotations

import json
import re
from dataclasses import dataclass
from typing import Any

PLANNER_PROMPT = """You plan routing for a PDF-grounded conversational RAG backend.
Return compact JSON with query_type, needs_memory, needs_rewrite, needs_doc_retrieval, confidence, and reason.
Valid query_type values: smalltalk, doc_qa, followup_doc_qa, doc_metadata, user_preference, system_action, out_of_scope."""

SMALLTALK_ENGLISH = {"hi", "hello", "hey", "thanks", "thank you", "ok", "okay"}
SMALLTALK_CHINESE = ("你好", "您好", "嗨", "哈喽", "谢谢", "多谢", "感谢", "再见", "拜拜")
METADATA_MARKERS = (
    "多少页",
    "页数",
    "几页",
    "文件名",
    "文档名",
    "当前文档",
    "解析状态",
    "page count",
    "how many pages",
    "file name",
    "document name",
    "current document",
    "parse status",
)
PREFERENCE_MARKERS = (
    "以后",
    "回答简洁",
    "简洁一点",
    "详细一点",
    "用中文",
    "用英文",
    "answer briefly",
    "be concise",
    "more detail",
)
FOLLOWUP_MARKERS = (
    "它",
    "这个",
    "那个",
    "上述",
    "刚才",
    "继续",
    "前者",
    "后者",
    "再详细说",
    "再说",
    "it",
    "this",
    "that",
    "above",
    "previous",
    "again",
    "continue",
    "former",
    "latter",
)


@dataclass(slots=True)
class QueryPlan:
    query_type: str
    needs_memory: bool
    needs_rewrite: bool
    needs_doc_retrieval: bool
    confidence: float
    reason: str

    @property
    def external_intent(self) -> str:
        return "RAG_Search" if self.needs_doc_retrieval else "Direct_Answer"

    def trace_fields(self) -> dict[str, object]:
        return {
            "query_type": self.query_type,
            "needs_memory": self.needs_memory,
            "needs_rewrite": self.needs_rewrite,
            "needs_doc_retrieval": self.needs_doc_retrieval,
            "query_plan_confidence": self.confidence,
            "query_plan_reason": self.reason,
        }


def plan_query(question: str, *, has_active_document: bool) -> QueryPlan:
    normalized = _normalize(question)
    compact = _compact(question)

    if _is_smalltalk(normalized, compact):
        return QueryPlan("smalltalk", False, False, False, 0.98, "Small talk fast path.")

    if _contains_any(normalized, METADATA_MARKERS):
        return QueryPlan("doc_metadata", False, False, False, 0.92, "Document metadata fast path.")

    if _contains_any(normalized, PREFERENCE_MARKERS):
        return QueryPlan("user_preference", False, False, False, 0.75, "User preference fast path.")

    if _looks_like_followup(normalized, compact):
        return QueryPlan(
            "followup_doc_qa",
            True,
            True,
            True,
            0.84 if has_active_document else 0.76,
            "Question contains a follow-up marker or lacks an explicit subject.",
        )

    return QueryPlan(
        "doc_qa",
        False,
        False,
        True,
        0.72 if has_active_document else 0.62,
        "Default document-grounded question route.",
    )


def plan_from_model_response(response: str | None) -> QueryPlan | None:
    if not response:
        return None
    try:
        payload = json.loads(response)
    except json.JSONDecodeError:
        return None
    if not isinstance(payload, dict):
        return None
    return _plan_from_payload(payload)


def _plan_from_payload(payload: dict[str, Any]) -> QueryPlan | None:
    query_type = str(payload.get("query_type") or "")
    valid_types = {
        "smalltalk",
        "doc_qa",
        "followup_doc_qa",
        "doc_metadata",
        "user_preference",
        "system_action",
        "out_of_scope",
    }
    if query_type not in valid_types:
        return None

    needs_memory = bool(payload.get("needs_memory"))
    needs_rewrite = bool(payload.get("needs_rewrite"))
    needs_doc_retrieval = bool(payload.get("needs_doc_retrieval"))
    if query_type in {"smalltalk", "doc_metadata", "user_preference", "system_action", "out_of_scope"}:
        needs_memory = False
        needs_rewrite = False
        needs_doc_retrieval = False

    return QueryPlan(
        query_type=query_type,
        needs_memory=needs_memory,
        needs_rewrite=needs_rewrite,
        needs_doc_retrieval=needs_doc_retrieval,
        confidence=float(payload.get("confidence") or 0.5),
        reason=str(payload.get("reason") or "Model planner route."),
    )


def _normalize(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def _compact(text: str) -> str:
    return re.sub(r"[\s,.!?;:，。！？；：、]+", "", text.strip().lower())


def _contains_any(normalized: str, markers: tuple[str, ...]) -> bool:
    return any(marker in normalized for marker in markers)


def _is_smalltalk(normalized: str, compact: str) -> bool:
    if normalized in SMALLTALK_ENGLISH:
        return True
    if not compact or len(compact) > 12:
        return False
    return any(token in compact for token in SMALLTALK_CHINESE)


def _looks_like_followup(normalized: str, compact: str) -> bool:
    if _contains_any(normalized, FOLLOWUP_MARKERS):
        return True
    if len(compact) <= 10 and any(marker in compact for marker in ("吗", "呢", "为什么", "怎么", "优点")):
        return True
    english_words = normalized.split()
    return 0 < len(english_words) <= 5 and any(word in english_words for word in {"why", "how", "what"})

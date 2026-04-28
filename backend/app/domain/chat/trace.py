from __future__ import annotations

from backend.app.domain.chat.planning import QueryPlan


def build_base_trace(plan: QueryPlan) -> dict[str, object]:
    return {
        **plan.trace_fields(),
        "context_strategy": "none",
        "selected_memory_ids": [],
        "memory_hit_count": 0,
        "rewrite_used_memory": False,
        "memory_ambiguous": False,
    }

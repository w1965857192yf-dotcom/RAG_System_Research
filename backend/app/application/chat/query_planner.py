from __future__ import annotations

from backend.app.domain.chat.planning import PLANNER_PROMPT, QueryPlan, plan_from_model_response, plan_query
from backend.app.domain.chat.ports import ChatModelPort


class QueryPlanner:
    def __init__(self, model_port: ChatModelPort | None = None) -> None:
        self.model_port = model_port

    def plan(self, question: str, *, has_active_document: bool) -> QueryPlan:
        heuristic_plan = plan_query(question, has_active_document=has_active_document)
        if heuristic_plan.query_type != "doc_qa" or self.model_port is None or not self.model_port.enabled:
            return heuristic_plan

        model_plan = plan_from_model_response(
            self.model_port.complete(
                PLANNER_PROMPT,
                "Question: {question}\nHas active document: {has_active_document}",
                {"question": question, "has_active_document": has_active_document},
            )
        )
        return model_plan or heuristic_plan


__all__ = ["QueryPlan", "QueryPlanner"]

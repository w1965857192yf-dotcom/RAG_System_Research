from __future__ import annotations

from backend.app.domain.chat.planning import plan_query


def test_planner_routes_smalltalk_without_memory_or_retrieval() -> None:
    plan = plan_query("你好", has_active_document=True)

    assert plan.query_type == "smalltalk"
    assert plan.needs_memory is False
    assert plan.needs_rewrite is False
    assert plan.needs_doc_retrieval is False
    assert plan.external_intent == "Direct_Answer"


def test_planner_routes_document_metadata_without_retrieval() -> None:
    plan = plan_query("这篇 PDF 有多少页？", has_active_document=True)

    assert plan.query_type == "doc_metadata"
    assert plan.needs_memory is False
    assert plan.needs_rewrite is False
    assert plan.needs_doc_retrieval is False
    assert plan.external_intent == "Direct_Answer"


def test_planner_detects_followup_document_question() -> None:
    plan = plan_query("它有什么优点？", has_active_document=True)

    assert plan.query_type == "followup_doc_qa"
    assert plan.needs_memory is True
    assert plan.needs_rewrite is True
    assert plan.needs_doc_retrieval is True
    assert plan.external_intent == "RAG_Search"


def test_planner_routes_independent_document_question() -> None:
    plan = plan_query("文档中的前端框架是什么？", has_active_document=True)

    assert plan.query_type == "doc_qa"
    assert plan.needs_memory is False
    assert plan.needs_rewrite is False
    assert plan.needs_doc_retrieval is True
    assert plan.external_intent == "RAG_Search"


def test_planner_keeps_retrieval_need_when_document_is_missing() -> None:
    plan = plan_query("文档中的前端框架是什么？", has_active_document=False)

    assert plan.query_type == "doc_qa"
    assert plan.needs_doc_retrieval is True
    assert plan.external_intent == "RAG_Search"

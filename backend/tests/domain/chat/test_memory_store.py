from __future__ import annotations

from backend.app.domain.chat.memory_rules import infer_topic_label, prepare_memory_record
from backend.app.domain.chat.planning import QueryPlan
from backend.app.domain.retrieval.contracts import Reference


def build_plan(query_type: str = "doc_qa") -> QueryPlan:
    return QueryPlan(
        query_type=query_type,
        needs_memory=query_type == "followup_doc_qa",
        needs_rewrite=query_type == "followup_doc_qa",
        needs_doc_retrieval=query_type in {"doc_qa", "followup_doc_qa"},
        confidence=0.9,
        reason="test",
    )


def build_reference(document_id: str) -> Reference:
    return Reference(
        chunk_id="chunk-1",
        chunk_type="page",
        doc_id=document_id,
        doc_name="Test PDF",
        file_url="/api/documents/doc/content",
        pages=[2],
        default_page=2,
        score=0.91,
        preview_text="Vue Vite framework is described on this page.",
    )


def test_prepare_memory_record_builds_persistable_fields() -> None:
    prepared = prepare_memory_record(
        document_id="doc-1",
        user_message_id="user-1",
        assistant_message_id="assistant-1",
        plan=build_plan(),
        original_question="Which page explains Vue Vite?",
        rewritten_question="Which page explains Vue Vite?",
        answer="It is on page 2.",
        references=[build_reference("doc-1")],
    )

    assert prepared is not None
    assert prepared.document_id == "doc-1"
    assert prepared.cited_pages == [2]
    assert prepared.cited_chunk_ids == ["chunk-1"]
    assert prepared.importance_score >= 0.45
    assert "Topic:" in prepared.embedding_text


def test_prepare_memory_record_skips_smalltalk_and_no_evidence_answers() -> None:
    assert (
        prepare_memory_record(
            document_id=None,
            user_message_id="user-smalltalk",
            assistant_message_id="assistant-smalltalk",
            plan=build_plan("smalltalk"),
            original_question="hello",
            rewritten_question="hello",
            answer="你好",
            references=[],
        )
        is None
    )
    assert (
        prepare_memory_record(
            document_id=None,
            user_message_id="user-empty",
            assistant_message_id="assistant-empty",
            plan=build_plan("doc_qa"),
            original_question="What does the PDF say?",
            rewritten_question="What does the PDF say?",
            answer="证据不足",
            references=[],
        )
        is None
    )


def test_infer_topic_label_prefers_meaningful_subject() -> None:
    assert infer_topic_label("What does the document say about Vue Vite framework?") == "Vue Vite framework"

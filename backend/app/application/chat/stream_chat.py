from __future__ import annotations

import json
import time
from collections.abc import Iterator

from backend.app.application.chat.direct_responses import (
    MISSING_DOCUMENT_FALLBACK,
    NO_EVIDENCE_FALLBACK,
    OUT_OF_SCOPE_FALLBACK,
    SMALLTALK_FALLBACK,
    SYSTEM_ACTION_FALLBACK,
    USER_PREFERENCE_FALLBACK,
    build_document_metadata_answer,
)
from backend.app.application.chat.query_planner import QueryPlanner
from backend.app.application.chat.question_rewriter import QuestionRewriter
from backend.app.application.chat.stream_types import ChatStreamEvent, ModelPrompt, PreparedQuery
from backend.app.application.chat.trace import build_base_trace
from backend.app.core.errors import NotFoundError
from backend.app.domain.chat.context_rules import MemorySelectionResult, select_memories
from backend.app.domain.chat.memory_rules import MemoryRecordDraft, prepare_memory_record
from backend.app.domain.chat.ports import (
    ChatModelPort,
    ChatSessionRepositoryPort,
    ConversationMemoryRepositoryPort,
    EmbeddingPort,
    RetrievalPort,
)
from backend.app.domain.chat.planning import QueryPlan
from backend.app.domain.chat.types import ChatMessageSnapshot, SessionSnapshot
from backend.app.domain.documents.ports import DocumentRepositoryPort
from backend.app.domain.documents.types import DocumentSnapshot
from backend.app.domain.retrieval.contracts import Reference, RetrievedChunk

DIRECT_ANSWER_PROMPT = """You are a helpful assistant inside a traceable PDF RAG system.
Reply briefly in Chinese. If the user is greeting you or asking about workflow, answer directly without inventing document evidence."""

RAG_ANSWER_PROMPT = """You are answering with evidence from a PDF.
Use only the provided context. If the evidence is insufficient, explicitly say the evidence is insufficient.
Answer in Chinese and do not fabricate references."""

STREAM_ERROR_MESSAGE = "本轮回答生成失败，请稍后重试。"


class StreamChatUseCase:
    def __init__(
        self,
        *,
        session_repository: ChatSessionRepositoryPort,
        document_repository: DocumentRepositoryPort,
        query_planner: QueryPlanner,
        question_rewriter: QuestionRewriter,
        retrieval_port: RetrievalPort,
        memory_repository: ConversationMemoryRepositoryPort,
        embedding_port: EmbeddingPort,
        chat_model: ChatModelPort,
        model_name: str | None = None,
    ) -> None:
        self.session_repository = session_repository
        self.document_repository = document_repository
        self.query_planner = query_planner
        self.question_rewriter = question_rewriter
        self.retrieval_port = retrieval_port
        self.memory_repository = memory_repository
        self.embedding_port = embedding_port
        self.chat_model = chat_model
        self.model_name = model_name

    def build_stream(
        self,
        *,
        session_id: str,
        question: str,
        document_id: str | None = None,
    ) -> Iterator[ChatStreamEvent]:
        session = self._load_session(session_id)
        document = self._resolve_document(session, document_id)
        user_message = self.session_repository.create_user_message(session.id, question)
        started = time.perf_counter()

        def event_stream() -> Iterator[ChatStreamEvent]:
            prepared: PreparedQuery | None = None
            try:
                prepared = self._prepare_query(question, session, document)
                yield ChatStreamEvent(
                    "meta",
                    {
                        "session_id": session.id,
                        "user_message_id": user_message.id,
                        "intent": prepared.intent,
                        "rewritten_question": prepared.rewritten_question,
                    },
                )

                if prepared.references:
                    yield ChatStreamEvent("references", {"items": [_reference_to_payload(item) for item in prepared.references]})

                answer_parts: list[str] = []
                for chunk in self._stream_answer(prepared):
                    answer_parts.append(chunk)
                    yield ChatStreamEvent("delta", {"content": chunk})

                answer = "".join(answer_parts) or prepared.fallback_answer
                duration_ms = int((time.perf_counter() - started) * 1000)
                prepared.retrieval_trace["duration_ms"] = max(
                    duration_ms,
                    int(prepared.retrieval_trace.get("duration_ms") or 0),
                )
                assistant_message = self.session_repository.create_assistant_message(
                    session.id,
                    content=answer,
                    intent=prepared.intent,
                    rewritten_question=prepared.rewritten_question,
                    references_json=json.dumps([_reference_to_payload(item) for item in prepared.references], ensure_ascii=False),
                    retrieval_trace_json=json.dumps(prepared.retrieval_trace, ensure_ascii=False),
                )
                self.session_repository.create_qa_log(
                    {
                        "session_id": session.id,
                        "message_id": assistant_message.id,
                        "question": question,
                        "rewritten_question": prepared.rewritten_question,
                        "answer": answer,
                        "retrieved_chunk_ids": json.dumps([item.chunk_id for item in prepared.references], ensure_ascii=False),
                        "reference_payload": json.dumps([_reference_to_payload(item) for item in prepared.references], ensure_ascii=False),
                        "retrieval_trace": json.dumps(prepared.retrieval_trace, ensure_ascii=False),
                        "model_name": self.model_name if self.chat_model.enabled else None,
                        "latency_ms": duration_ms,
                    }
                )
                self._save_turn_memory(
                    session_id=session.id,
                    document_id=prepared.document_id,
                    user_message_id=user_message.id,
                    assistant_message_id=assistant_message.id,
                    plan=prepared.query_plan,
                    original_question=question,
                    rewritten_question=prepared.rewritten_question,
                    answer=answer,
                    references=prepared.references,
                )
                selected_memory_ids = [
                    str(item) for item in prepared.retrieval_trace.get("selected_memory_ids", []) if item
                ]
                if selected_memory_ids and not prepared.retrieval_trace.get("memory_ambiguous"):
                    self.memory_repository.mark_used(selected_memory_ids)

                yield ChatStreamEvent(
                    "end",
                    {
                        "assistant_message_id": assistant_message.id,
                        "session_id": session.id,
                        "trace_summary": {
                            "intent": prepared.intent,
                            "rewritten_question": prepared.rewritten_question,
                            "hit_count": len(prepared.references),
                            "top_score": prepared.retrieval_trace.get("top_score"),
                            "duration_ms": prepared.retrieval_trace.get("duration_ms", 0),
                            "grounded": prepared.retrieval_trace.get("grounded", False),
                        },
                        "retrieval_trace": prepared.retrieval_trace,
                    },
                )
            except Exception as exc:
                duration_ms = int((time.perf_counter() - started) * 1000)
                yield self._save_stream_error(
                    session_id=session.id,
                    question=question,
                    prepared=prepared,
                    exc=exc,
                    duration_ms=duration_ms,
                )

        return event_stream()

    def _prepare_query(
        self,
        question: str,
        session: SessionSnapshot,
        document: DocumentSnapshot | None,
    ) -> PreparedQuery:
        plan = self.query_planner.plan(question, has_active_document=document is not None)
        base_trace = build_base_trace(plan)

        if plan.query_type == "smalltalk":
            return self._build_direct_prepared(
                plan=plan,
                question=question,
                trace=base_trace,
                strategy="direct_answer",
                fallback_answer=SMALLTALK_FALLBACK,
            )

        if plan.query_type == "user_preference":
            return self._build_direct_prepared(
                plan=plan,
                question=question,
                trace=base_trace,
                strategy="user_preference_ack",
                fallback_answer=USER_PREFERENCE_FALLBACK,
                use_model=False,
            )

        if plan.query_type == "doc_metadata":
            return self._build_direct_prepared(
                plan=plan,
                question=question,
                trace=base_trace,
                strategy="document_metadata",
                fallback_answer=build_document_metadata_answer(question, document),
                use_model=False,
            )

        if plan.query_type == "system_action":
            return self._build_direct_prepared(
                plan=plan,
                question=question,
                trace=base_trace,
                strategy="system_action",
                fallback_answer=SYSTEM_ACTION_FALLBACK,
                use_model=False,
            )

        if plan.query_type == "out_of_scope":
            return self._build_direct_prepared(
                plan=plan,
                question=question,
                trace=base_trace,
                strategy="out_of_scope",
                fallback_answer=OUT_OF_SCOPE_FALLBACK,
                use_model=False,
            )

        if plan.needs_doc_retrieval and document is None:
            trace = {
                **base_trace,
                "mode": "rag",
                "retrieved_count": 0,
                "top_score": None,
                "grounded": False,
                "duration_ms": 0,
                "strategy": "missing_document",
                "rerank_enabled": False,
                "hybrid_enabled": False,
                "bridge_hit_count": 0,
            }
            return PreparedQuery(
                intent=plan.external_intent,
                query_plan=plan,
                rewritten_question=question,
                document_id=None,
                references=[],
                retrieval_trace=trace,
                answer_prompt=None,
                fallback_answer=MISSING_DOCUMENT_FALLBACK,
            )

        selection = self._select_context(question, plan, session, document)
        if selection.ambiguous:
            trace = {
                **base_trace,
                **selection.trace,
                "mode": "direct",
                "retrieved_count": 0,
                "top_score": None,
                "grounded": False,
                "duration_ms": 0,
                "strategy": "clarify_ambiguous_memory",
                "rerank_enabled": False,
                "hybrid_enabled": False,
                "bridge_hit_count": 0,
            }
            return PreparedQuery(
                intent=plan.external_intent,
                query_plan=plan,
                rewritten_question=question,
                document_id=document.id if document else None,
                references=[],
                retrieval_trace=trace,
                answer_prompt=None,
                fallback_answer=selection.clarification_question or "你这里指的是哪一个主题？",
            )

        latest_turn = self._latest_turn(session)
        rewritten_question = self.question_rewriter.rewrite(
            question=question,
            plan=plan,
            selected_memories=selection.selected_memories,
            latest_turn=latest_turn,
            document=document,
        )

        retrieval = self.retrieval_port.retrieve(document.id, rewritten_question)
        trace = {**retrieval.trace, **base_trace, **selection.trace}
        if not retrieval.references:
            return PreparedQuery(
                intent=plan.external_intent,
                query_plan=plan,
                rewritten_question=rewritten_question,
                document_id=document.id,
                references=[],
                retrieval_trace=trace,
                answer_prompt=None,
                fallback_answer=NO_EVIDENCE_FALLBACK,
            )

        context = self._build_rag_context(document.display_name, retrieval.chunks)
        trace["grounded"] = True
        return PreparedQuery(
            intent=plan.external_intent,
            query_plan=plan,
            rewritten_question=rewritten_question,
            document_id=document.id,
            references=retrieval.references,
            retrieval_trace=trace,
            answer_prompt=ModelPrompt(
                system_prompt=RAG_ANSWER_PROMPT,
                human_prompt="问题：{question}\n\n上下文：\n{context}",
                variables={"question": rewritten_question, "context": context},
            ),
            fallback_answer=self._build_rag_fallback_answer(retrieval.chunks),
        )

    def _select_context(
        self,
        question: str,
        plan: QueryPlan,
        session: SessionSnapshot,
        document: DocumentSnapshot | None,
    ) -> MemorySelectionResult:
        memories = self.memory_repository.list_for_session(session.id)
        query_vector = None
        if plan.needs_memory and memories:
            query_vector = self.embedding_port.embed_text(question)
        return select_memories(
            question=question,
            plan=plan,
            memories=memories,
            query_vector=query_vector,
            document_id=document.id if document else None,
            similarity_fn=self.embedding_port.cosine_similarity,
        )

    def _save_turn_memory(
        self,
        *,
        session_id: str,
        document_id: str | None,
        user_message_id: str,
        assistant_message_id: str,
        plan: QueryPlan,
        original_question: str,
        rewritten_question: str,
        answer: str,
        references: list[Reference],
    ) -> None:
        prepared = prepare_memory_record(
            document_id=document_id,
            user_message_id=user_message_id,
            assistant_message_id=assistant_message_id,
            plan=plan,
            original_question=original_question,
            rewritten_question=rewritten_question,
            answer=answer,
            references=references,
        )
        if prepared is None:
            return

        draft = MemoryRecordDraft(
            session_id=session_id,
            document_id=prepared.document_id,
            user_message_id=prepared.user_message_id,
            assistant_message_id=prepared.assistant_message_id,
            query_type=prepared.query_type,
            original_question=prepared.original_question,
            rewritten_question=prepared.rewritten_question,
            answer_summary=prepared.answer_summary,
            topic_label=prepared.topic_label,
            knowledge_tags=[prepared.topic_label],
            cited_chunk_ids=prepared.cited_chunk_ids,
            cited_pages=prepared.cited_pages,
            importance_score=prepared.importance_score,
            embedding_text=prepared.embedding_text,
            embedding_vector=self.embedding_port.embed_text(prepared.embedding_text),
            embedding_model=self.embedding_port.backend_name,
        )
        self.memory_repository.save(draft)

    def _build_direct_prepared(
        self,
        *,
        plan: QueryPlan,
        question: str,
        trace: dict[str, object],
        strategy: str,
        fallback_answer: str,
        use_model: bool = True,
    ) -> PreparedQuery:
        trace.update(
            {
                "mode": "direct",
                "retrieved_count": 0,
                "top_score": None,
                "grounded": False,
                "duration_ms": 0,
                "strategy": strategy,
                "rerank_enabled": False,
                "hybrid_enabled": False,
                "bridge_hit_count": 0,
            }
        )
        return PreparedQuery(
            intent="Direct_Answer",
            query_plan=plan,
            rewritten_question=question,
            document_id=None,
            references=[],
            retrieval_trace=trace,
            answer_prompt=(
                ModelPrompt(
                    system_prompt=DIRECT_ANSWER_PROMPT,
                    human_prompt="{question}",
                    variables={"question": question},
                )
                if use_model
                else None
            ),
            fallback_answer=fallback_answer,
        )

    def _stream_answer(self, prepared: PreparedQuery) -> Iterator[str]:
        prompt = prepared.answer_prompt
        if prompt is None:
            yield from self._iterate_text(prepared.fallback_answer)
            return

        emitted = False
        for chunk in self.chat_model.stream(prompt.system_prompt, prompt.human_prompt, prompt.variables):
            if not chunk:
                continue
            emitted = True
            yield chunk

        if not emitted:
            yield from self._iterate_text(prepared.fallback_answer)

    def _save_stream_error(
        self,
        *,
        session_id: str,
        question: str,
        prepared: PreparedQuery | None,
        exc: Exception,
        duration_ms: int,
    ) -> ChatStreamEvent:
        trace = dict(prepared.retrieval_trace) if prepared is not None else {}
        trace.update(
            {
                "mode": "error",
                "strategy": "stream_error",
                "retrieved_count": 0,
                "top_score": None,
                "grounded": False,
                "duration_ms": duration_ms,
                "error_type": type(exc).__name__,
                "error_message": str(exc),
            }
        )
        intent = prepared.intent if prepared is not None else "Direct_Answer"
        rewritten_question = prepared.rewritten_question if prepared is not None else question
        assistant_message = self.session_repository.create_assistant_message(
            session_id,
            content=STREAM_ERROR_MESSAGE,
            intent=intent,
            rewritten_question=rewritten_question,
            references_json="[]",
            retrieval_trace_json=json.dumps(trace, ensure_ascii=False),
        )
        self.session_repository.create_qa_log(
            {
                "session_id": session_id,
                "message_id": assistant_message.id,
                "question": question,
                "rewritten_question": rewritten_question,
                "answer": STREAM_ERROR_MESSAGE,
                "retrieved_chunk_ids": "[]",
                "reference_payload": "[]",
                "retrieval_trace": json.dumps(trace, ensure_ascii=False),
                "model_name": self.model_name if self.chat_model.enabled else None,
                "latency_ms": duration_ms,
            }
        )
        return ChatStreamEvent(
            "error",
            {
                "assistant_message_id": assistant_message.id,
                "session_id": session_id,
                "message": STREAM_ERROR_MESSAGE,
                "error_type": type(exc).__name__,
                "retrieval_trace": trace,
            },
        )

    def _load_session(self, session_id: str) -> SessionSnapshot:
        session = self.session_repository.get_loaded(session_id)
        if session is None:
            raise NotFoundError("Session not found")
        return session

    def _resolve_document(self, session: SessionSnapshot, requested_document_id: str | None) -> DocumentSnapshot | None:
        if requested_document_id:
            document = self.document_repository.get(requested_document_id)
            if document is None:
                raise NotFoundError("Document not found")
            self.session_repository.set_active_document(session.id, document)
            return document
        return session.active_document

    @staticmethod
    def _latest_turn(session: SessionSnapshot) -> list[ChatMessageSnapshot]:
        return list(session.messages)[-2:]

    @staticmethod
    def _build_rag_context(document_name: str, chunks: list[RetrievedChunk]) -> str:
        context_blocks: list[str] = []
        for index, chunk in enumerate(chunks, start=1):
            context_blocks.append(
                "\n".join(
                    [
                        f"[资料 {index}]",
                        f"文档: {document_name}",
                        f"页码: {', '.join(str(page) for page in chunk.pages)}",
                        f"分数: {chunk.score:.4f}",
                        chunk.text,
                    ]
                )
            )
        return "\n\n".join(context_blocks)

    @staticmethod
    def _build_rag_fallback_answer(chunks: list[RetrievedChunk]) -> str:
        evidence = "；".join(chunk.preview_text for chunk in chunks[:3])
        return f"根据当前文档证据，和问题最相关的内容包括：{evidence}"

    @staticmethod
    def _iterate_text(text: str) -> Iterator[str]:
        for character in text:
            yield character


def _reference_to_payload(reference: Reference) -> dict[str, object]:
    return {
        "chunk_id": reference.chunk_id,
        "chunk_type": reference.chunk_type,
        "doc_id": reference.doc_id,
        "doc_name": reference.doc_name,
        "file_url": reference.file_url,
        "pages": reference.pages,
        "default_page": reference.default_page,
        "score": reference.score,
        "preview_text": reference.preview_text,
    }

from __future__ import annotations

import json
import time
from collections.abc import Iterator
from dataclasses import dataclass

from fastapi import BackgroundTasks, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload, sessionmaker

from backend.app.core.config import Settings, get_settings
from backend.app.db.models import ChatMessage, ChatSession, Document, QALog
from backend.app.domain.chat.intent_router import IntentRouter
from backend.app.domain.chat.summarizer import ConversationSummarizer
from backend.app.domain.retrieval.contracts import RetrievedChunk
from backend.app.domain.retrieval.pipeline import RetrievalPipeline
from backend.app.integrations.llm import ChatModelProvider
from backend.app.schemas.chat import ChatQueryRequest
from backend.app.schemas.common import ReferenceItem

DIRECT_ANSWER_PROMPT = """You are a helpful assistant inside a traceable PDF RAG system.
Reply briefly in Chinese. If the user is greeting you or asking about workflow, answer directly without inventing document evidence."""

RAG_ANSWER_PROMPT = """You are answering with evidence from a PDF.
Use only the provided context. If the evidence is insufficient, explicitly say the evidence is insufficient.
Answer in Chinese and do not fabricate references."""


@dataclass(slots=True)
class ModelPrompt:
    system_prompt: str
    human_prompt: str
    variables: dict[str, object]


@dataclass(slots=True)
class PreparedQuery:
    intent: str
    rewritten_question: str
    references: list[ReferenceItem]
    retrieval_trace: dict[str, object]
    answer_prompt: ModelPrompt | None
    fallback_answer: str


class ChatService:
    def __init__(self, db: Session, settings: Settings | None = None) -> None:
        self.db = db
        self.settings = settings or get_settings()
        self.model_provider = ChatModelProvider(self.settings)
        self.intent_router = IntentRouter(self.model_provider)
        self.summarizer = ConversationSummarizer(self.model_provider)
        self.retrieval_pipeline = RetrievalPipeline(db, self.settings)

    def build_stream(
        self,
        payload: ChatQueryRequest,
        background_tasks: BackgroundTasks | None = None,
    ) -> Iterator[str]:
        session = self._load_session(payload.session_id)
        document = self._resolve_document(session, payload.document_id)
        user_message = self._create_user_message(session.id, payload.question)
        started = time.perf_counter()
        prepared = self._prepare_query(payload.question, session, document)
        current_summary = session.session_summary or ""

        def event_stream() -> Iterator[str]:
            yield self._to_sse(
                "meta",
                {
                    "session_id": session.id,
                    "user_message_id": user_message.id,
                    "intent": prepared.intent,
                    "rewritten_question": prepared.rewritten_question,
                    "conversation_summary": current_summary,
                },
            )

            if prepared.references:
                yield self._to_sse("references", {"items": [item.model_dump() for item in prepared.references]})

            answer_parts: list[str] = []
            for chunk in self._stream_answer(prepared):
                answer_parts.append(chunk)
                yield self._to_sse("delta", {"content": chunk})

            answer = "".join(answer_parts) or prepared.fallback_answer
            duration_ms = int((time.perf_counter() - started) * 1000)
            prepared.retrieval_trace["duration_ms"] = max(
                duration_ms,
                int(prepared.retrieval_trace.get("duration_ms") or 0),
            )
            assistant_message = self._create_assistant_message(session.id, prepared, answer)
            self._create_qa_log(session.id, assistant_message.id, payload.question, prepared, answer, duration_ms)
            self._schedule_session_summary_refresh(session.id, background_tasks)

            yield self._to_sse(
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
                    "conversation_summary": current_summary,
                },
            )

        return event_stream()

    def _prepare_query(
        self,
        question: str,
        session: ChatSession,
        document: Document | None,
    ) -> PreparedQuery:
        recent_messages = list(session.messages)[-self.settings.recent_message_limit :]
        rewritten_question = self.summarizer.rewrite_question(question, recent_messages, session.session_summary)
        intent = self.intent_router.route(question, rewritten_question, session.session_summary)

        if intent == "Direct_Answer":
            return PreparedQuery(
                intent="Direct_Answer",
                rewritten_question=question,
                references=[],
                retrieval_trace={
                    "mode": "direct",
                    "retrieved_count": 0,
                    "top_score": None,
                    "grounded": False,
                    "duration_ms": 0,
                    "strategy": "direct_answer",
                    "rerank_enabled": False,
                    "hybrid_enabled": False,
                    "bridge_hit_count": 0,
                },
                answer_prompt=ModelPrompt(
                    system_prompt=DIRECT_ANSWER_PROMPT,
                    human_prompt="{question}",
                    variables={"question": question},
                ),
                fallback_answer="你好，我可以帮你结合当前 PDF 资料回答问题，也可以直接处理简单的问候和流程类问题。",
            )

        if document is None:
            return PreparedQuery(
                intent="RAG_Search",
                rewritten_question=rewritten_question,
                references=[],
                retrieval_trace={
                    "mode": "rag",
                    "retrieved_count": 0,
                    "top_score": None,
                    "grounded": False,
                    "duration_ms": 0,
                    "strategy": "missing_document",
                    "rerank_enabled": False,
                    "hybrid_enabled": False,
                    "bridge_hit_count": 0,
                },
                answer_prompt=None,
                fallback_answer="当前会话还没有绑定可检索的 PDF 文档，请先上传并选择一个文档。",
            )

        retrieval = self.retrieval_pipeline.retrieve(document.id, rewritten_question)
        if not retrieval.references:
            return PreparedQuery(
                intent="RAG_Search",
                rewritten_question=rewritten_question,
                references=[],
                retrieval_trace=retrieval.trace,
                answer_prompt=None,
                fallback_answer="当前资料不足以支持确定答案，请尝试换一种问法，或确认问题是否与当前 PDF 内容相关。",
            )

        context = self._build_rag_context(document.display_name, retrieval.chunks)
        retrieval.trace["grounded"] = True
        return PreparedQuery(
            intent="RAG_Search",
            rewritten_question=rewritten_question,
            references=retrieval.references,
            retrieval_trace=retrieval.trace,
            answer_prompt=ModelPrompt(
                system_prompt=RAG_ANSWER_PROMPT,
                human_prompt="问题：{question}\n\n上下文：\n{context}",
                variables={"question": rewritten_question, "context": context},
            ),
            fallback_answer=self._build_rag_fallback_answer(retrieval.chunks),
        )

    def _stream_answer(self, prepared: PreparedQuery) -> Iterator[str]:
        prompt = prepared.answer_prompt
        if prompt is None:
            yield from self._iterate_text(prepared.fallback_answer)
            return

        emitted = False
        for chunk in self.model_provider.stream(prompt.system_prompt, prompt.human_prompt, prompt.variables):
            if not chunk:
                continue
            emitted = True
            yield chunk

        if not emitted:
            yield from self._iterate_text(prepared.fallback_answer)

    def _load_session(self, session_id: str) -> ChatSession:
        session = self.db.scalar(
            select(ChatSession)
            .where(ChatSession.id == session_id)
            .options(selectinload(ChatSession.messages), selectinload(ChatSession.active_document))
        )
        if session is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
        return session

    def _resolve_document(self, session: ChatSession, requested_document_id: str | None) -> Document | None:
        if requested_document_id:
            document = self.db.get(Document, requested_document_id)
            if document is None:
                raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
            session.active_document_id = requested_document_id
            self.db.commit()
            self.db.refresh(session, attribute_names=["active_document"])
            return document
        return session.active_document

    def _create_user_message(self, session_id: str, question: str) -> ChatMessage:
        message = ChatMessage(session_id=session_id, role="user", content=question)
        self.db.add(message)
        self.db.commit()
        self.db.refresh(message)
        return message

    def _create_assistant_message(self, session_id: str, prepared: PreparedQuery, answer: str) -> ChatMessage:
        message = ChatMessage(
            session_id=session_id,
            role="assistant",
            content=answer,
            intent=prepared.intent,
            rewritten_question=prepared.rewritten_question,
            references_json=json.dumps([item.model_dump() for item in prepared.references], ensure_ascii=False),
            retrieval_trace_json=json.dumps(prepared.retrieval_trace, ensure_ascii=False),
        )
        self.db.add(message)
        self.db.commit()
        self.db.refresh(message)
        return message

    def _create_qa_log(
        self,
        session_id: str,
        message_id: str,
        question: str,
        prepared: PreparedQuery,
        answer: str,
        latency_ms: int,
    ) -> None:
        qa_log = QALog(
            session_id=session_id,
            message_id=message_id,
            question=question,
            rewritten_question=prepared.rewritten_question,
            answer=answer,
            retrieved_chunk_ids=json.dumps([item.chunk_id for item in prepared.references], ensure_ascii=False),
            reference_payload=json.dumps([item.model_dump() for item in prepared.references], ensure_ascii=False),
            retrieval_trace=json.dumps(prepared.retrieval_trace, ensure_ascii=False),
            model_name=self.settings.chat_model if self.model_provider.enabled else None,
            latency_ms=latency_ms,
        )
        self.db.add(qa_log)
        self.db.commit()

    def _schedule_session_summary_refresh(
        self,
        session_id: str,
        background_tasks: BackgroundTasks | None = None,
    ) -> None:
        if background_tasks is None:
            self._refresh_session_summary(session_id)
            return
        bind = self.db.get_bind()
        engine = bind.engine if hasattr(bind, "engine") else bind
        session_factory = sessionmaker(bind=engine, autoflush=False, autocommit=False)
        background_tasks.add_task(self._refresh_session_summary_task, session_id, session_factory, self.settings)

    def _refresh_session_summary(self, session_id: str) -> str:
        session = self._load_session(session_id)
        session.session_summary = self.summarizer.summarize(list(session.messages))
        self.db.commit()
        self.db.refresh(session)
        return session.session_summary or ""

    @staticmethod
    def _refresh_session_summary_task(
        session_id: str,
        session_factory: sessionmaker,
        settings: Settings,
    ) -> None:
        db = session_factory()
        try:
            session = db.scalar(
                select(ChatSession).where(ChatSession.id == session_id).options(selectinload(ChatSession.messages))
            )
            if session is None:
                return
            summarizer = ConversationSummarizer(ChatModelProvider(settings))
            session.session_summary = summarizer.summarize(list(session.messages))
            db.commit()
        finally:
            db.close()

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

    @staticmethod
    def _to_sse(event: str, data: dict[str, object]) -> str:
        payload = json.dumps(data, ensure_ascii=False)
        return f"event: {event}\ndata: {payload}\n\n"

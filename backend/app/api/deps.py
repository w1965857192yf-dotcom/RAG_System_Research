from collections.abc import Generator

from fastapi import Depends
from sqlalchemy.orm import Session

from backend.app.application.chat.query_planner import QueryPlanner
from backend.app.application.chat.question_rewriter import QuestionRewriter
from backend.app.application.chat.stream_chat import StreamChatUseCase
from backend.app.application.documents.queries import DocumentContentQuery, DocumentPreviewQuery
from backend.app.application.documents.service import DocumentService
from backend.app.application.sessions.service import SessionService
from backend.app.core.config import get_settings
from backend.app.infrastructure.files.pdf_parser import parse_pdf_document
from backend.app.infrastructure.db.chat_adapters import (
    SqlAlchemyChatSessionRepository,
    SqlAlchemyConversationMemoryRepository,
    SqlAlchemyDocumentRepository,
)
from backend.app.infrastructure.db.session import SessionLocal
from backend.app.infrastructure.llm.chat_model import ChatModelProvider
from backend.app.infrastructure.llm.embeddings import EmbeddingProvider
from backend.app.infrastructure.retrieval.pipeline import RetrievalPipeline
from backend.app.infrastructure.vector.qdrant_store import QdrantGateway


def get_db() -> Generator[Session, None, None]:
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def get_stream_chat_use_case(db: Session = Depends(get_db)) -> StreamChatUseCase:
    settings = get_settings()
    model = ChatModelProvider(settings)
    embedding = EmbeddingProvider(settings)
    session_repository = SqlAlchemyChatSessionRepository(db)
    document_repository = SqlAlchemyDocumentRepository(db)
    memory_repository = SqlAlchemyConversationMemoryRepository(db)
    return StreamChatUseCase(
        session_repository=session_repository,
        document_repository=document_repository,
        query_planner=QueryPlanner(model),
        question_rewriter=QuestionRewriter(model),
        retrieval_port=RetrievalPipeline(db, settings),
        memory_repository=memory_repository,
        embedding_port=embedding,
        chat_model=model,
        model_name=settings.chat_model,
    )


def build_document_service(db: Session) -> DocumentService:
    settings = get_settings()
    return DocumentService(
        db,
        embedding_provider=EmbeddingProvider(settings),
        vector_store=QdrantGateway(settings),
        parse_pdf=parse_pdf_document,
        settings=settings,
    )


def get_document_service(db: Session = Depends(get_db)) -> DocumentService:
    return build_document_service(db)


def get_document_content_query(db: Session = Depends(get_db)) -> DocumentContentQuery:
    return DocumentContentQuery(db)


def get_document_preview_query(db: Session = Depends(get_db)) -> DocumentPreviewQuery:
    return DocumentPreviewQuery(db)


def get_session_service(db: Session = Depends(get_db)) -> SessionService:
    return SessionService(db, documents=SqlAlchemyDocumentRepository(db))

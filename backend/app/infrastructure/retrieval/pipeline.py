from __future__ import annotations

from sqlalchemy.orm import Session

from backend.app.core.config import Settings
from backend.app.domain.retrieval.contracts import RetrievalResult
from backend.app.infrastructure.retrieval.dense_retriever import DenseRetriever


class RetrievalPipeline:
    def __init__(self, db: Session, settings: Settings) -> None:
        self.retriever = DenseRetriever(db, settings)

    def retrieve(self, document_id: str, query: str) -> RetrievalResult:
        return self.retriever.retrieve(document_id, query)

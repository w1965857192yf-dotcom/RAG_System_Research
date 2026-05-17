from __future__ import annotations

import logging
from dataclasses import dataclass
from typing import Any

from backend.app.core.config import Settings

try:  # pragma: no cover - optional dependency
    from qdrant_client import QdrantClient
    from qdrant_client.http.exceptions import UnexpectedResponse
    from qdrant_client.http.models import (
        Distance,
        FieldCondition,
        Filter,
        MatchValue,
        PayloadSchemaType,
        PointStruct,
        VectorParams,
    )
except Exception:  # pragma: no cover
    QdrantClient = None  # type: ignore[assignment]
    UnexpectedResponse = None  # type: ignore[assignment]
    Distance = None  # type: ignore[assignment]
    FieldCondition = None  # type: ignore[assignment]
    Filter = None  # type: ignore[assignment]
    MatchValue = None  # type: ignore[assignment]
    PayloadSchemaType = None  # type: ignore[assignment]
    PointStruct = None  # type: ignore[assignment]
    VectorParams = None  # type: ignore[assignment]


logger = logging.getLogger(__name__)


@dataclass(slots=True)
class VectorPoint:
    id: str
    vector: list[float]
    payload: dict[str, Any]


class QdrantGatewayError(RuntimeError):
    pass


class QdrantGateway:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._client = None
        self._doc_id_index_ready = False
        if QdrantClient is not None and settings.qdrant_url:
            try:
                self._client = QdrantClient(
                    url=settings.qdrant_url,
                    api_key=settings.qdrant_api_key or None,
                    timeout=settings.qdrant_timeout_seconds,
                )
            except Exception:
                logger.exception("Failed to initialize Qdrant client.")
                self._client = None

    @property
    def available(self) -> bool:
        return self._client is not None

    def upsert(self, points: list[VectorPoint]) -> bool:
        if not points or not self.available or PointStruct is None or VectorParams is None or Distance is None:
            return False
        vector_size = len(points[0].vector)
        try:
            self._ensure_collection(vector_size)
            self._ensure_doc_id_payload_index()
            self._client.upsert(
                collection_name=self.settings.qdrant_collection_name,
                points=[PointStruct(id=point.id, vector=point.vector, payload=point.payload) for point in points],
                wait=True,
            )
            return True
        except QdrantGatewayError:
            raise
        except Exception as exc:
            logger.exception(
                "Qdrant upsert failed for collection %s with %s points.",
                self.settings.qdrant_collection_name,
                len(points),
            )
            raise QdrantGatewayError(str(exc)) from exc

    def delete_document(self, document_id: str) -> None:
        if not self.available or Filter is None or FieldCondition is None or MatchValue is None:
            return
        try:
            self._client.delete(
                collection_name=self.settings.qdrant_collection_name,
                points_selector=Filter(
                    must=[
                        FieldCondition(
                            key="doc_id",
                            match=MatchValue(value=document_id),
                        )
                    ]
                ),
                wait=True,
            )
        except Exception:
            logger.exception("Failed to delete document %s from Qdrant.", document_id)
            return

    def delete_points(self, point_ids: list[str]) -> None:
        if not point_ids or not self.available:
            return
        try:
            self._client.delete(
                collection_name=self.settings.qdrant_collection_name,
                points_selector=point_ids,
                wait=True,
            )
        except Exception:
            logger.exception(
                "Failed to delete %s point(s) from Qdrant collection %s.",
                len(point_ids),
                self.settings.qdrant_collection_name,
            )
            return

    def reset_collection(self) -> bool:
        if not self.available:
            return False
        try:
            self._client.delete_collection(self.settings.qdrant_collection_name)
        except Exception:
            logger.exception("Failed to reset Qdrant collection %s.", self.settings.qdrant_collection_name)
            return False
        self._doc_id_index_ready = False
        return True

    def search(
        self,
        vector: list[float],
        document_id: str,
        limit: int,
        score_threshold: float | None = None,
    ) -> list[dict[str, Any]]:
        if not self.available or Filter is None or FieldCondition is None or MatchValue is None:
            return []
        try:
            query_filter = Filter(
                must=[
                    FieldCondition(
                        key="doc_id",
                        match=MatchValue(value=document_id),
                    )
                ]
            )
            if hasattr(self._client, "query_points"):
                response = self._client.query_points(
                    collection_name=self.settings.qdrant_collection_name,
                    query=vector,
                    limit=limit,
                    query_filter=query_filter,
                    with_payload=True,
                    with_vectors=False,
                    score_threshold=score_threshold,
                )
                results = list(response.points)
            else:
                results = self._client.search(
                    collection_name=self.settings.qdrant_collection_name,
                    query_vector=vector,
                    limit=limit,
                    query_filter=query_filter,
                    score_threshold=score_threshold,
                )
        except Exception:
            logger.exception("Qdrant search failed for document %s.", document_id)
            return []

        payloads: list[dict[str, Any]] = []
        for item in results:
            payload = dict(item.payload or {})
            payload["score"] = float(item.score)
            payloads.append(payload)
        return payloads

    def _ensure_collection(self, vector_size: int) -> None:
        try:
            self._client.get_collection(self.settings.qdrant_collection_name)
            return
        except Exception as exc:
            if not _is_missing_collection_error(exc):
                raise QdrantGatewayError(str(exc)) from exc

        try:
            self._client.recreate_collection(
                collection_name=self.settings.qdrant_collection_name,
                vectors_config=VectorParams(size=vector_size, distance=Distance.COSINE),
            )
            self._doc_id_index_ready = False
        except Exception as exc:
            raise QdrantGatewayError(str(exc)) from exc

    def _ensure_doc_id_payload_index(self) -> None:
        if not self.available or self._doc_id_index_ready:
            return
        field_schema = PayloadSchemaType.KEYWORD if PayloadSchemaType is not None else "keyword"
        try:
            self._client.create_payload_index(
                collection_name=self.settings.qdrant_collection_name,
                field_name="doc_id",
                field_schema=field_schema,
                wait=True,
            )
            self._doc_id_index_ready = True
        except Exception:
            logger.exception("Failed to create doc_id payload index for %s.", self.settings.qdrant_collection_name)
            return


def _is_missing_collection_error(exc: Exception) -> bool:
    if UnexpectedResponse is None:
        return False
    return isinstance(exc, UnexpectedResponse) and getattr(exc, "status_code", None) == 404

from __future__ import annotations

import json
import math
from collections.abc import Generator
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker

from backend.app.api.deps import get_db
from backend.app.core.config import get_settings
from backend.app.infrastructure.db.base import Base
from backend.app.main import app


@pytest.fixture()
def client(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Generator[tuple[TestClient, sessionmaker], None, None]:
    monkeypatch.setenv("SOURCE_DOCS_DIR", str(tmp_path / "source_docs"))
    monkeypatch.setenv("MANIFEST_DIR", str(tmp_path / "manifests"))
    monkeypatch.setenv("DATABASE_URL", f"sqlite:///{tmp_path / 'test.db'}")
    monkeypatch.setenv("OPENAI_API_KEY", "")
    monkeypatch.setenv("QDRANT_URL", "memory://qdrant")
    monkeypatch.setenv("QDRANT_API_KEY", "")
    get_settings.cache_clear()
    _install_in_memory_qdrant(monkeypatch)

    engine = create_engine(
        f"sqlite:///{tmp_path / 'test.db'}",
        connect_args={"check_same_thread": False},
    )
    testing_session_local = sessionmaker(bind=engine, autoflush=False, autocommit=False)
    Base.metadata.create_all(bind=engine)

    def override_get_db() -> Generator[Session, None, None]:
        db = testing_session_local()
        try:
            yield db
        finally:
            db.close()

    app.dependency_overrides[get_db] = override_get_db
    try:
        with TestClient(app) as test_client:
            yield test_client, testing_session_local
    finally:
        app.dependency_overrides.clear()
        Base.metadata.drop_all(bind=engine)
        get_settings.cache_clear()


def _install_in_memory_qdrant(monkeypatch: pytest.MonkeyPatch) -> None:
    from backend.app.infrastructure.vector import qdrant_store

    points_by_id: dict[str, object] = {}

    class FakeDistance:
        COSINE = "cosine"

    class FakePayloadSchemaType:
        KEYWORD = "keyword"

    class FakeVectorParams:
        def __init__(self, size: int, distance: str) -> None:
            self.size = size
            self.distance = distance

    class FakeMatchValue:
        def __init__(self, value: str) -> None:
            self.value = value

    class FakeFieldCondition:
        def __init__(self, key: str, match: FakeMatchValue) -> None:
            self.key = key
            self.match = match

    class FakeFilter:
        def __init__(self, must: list[FakeFieldCondition]) -> None:
            self.must = must

    class FakePointStruct:
        def __init__(self, id: str, vector: list[float], payload: dict[str, object]) -> None:
            self.id = id
            self.vector = vector
            self.payload = payload

    class FakeScoredPoint:
        def __init__(self, payload: dict[str, object], score: float) -> None:
            self.payload = payload
            self.score = score

    class FakeQueryResponse:
        def __init__(self, points: list[FakeScoredPoint]) -> None:
            self.points = points

    class FakeClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def get_collection(self, name: str) -> None:
            return None

        def recreate_collection(self, **kwargs) -> None:
            points_by_id.clear()

        def create_payload_index(self, **kwargs) -> None:
            return None

        def upsert(self, *, points: list[FakePointStruct], **kwargs) -> None:
            for point in points:
                points_by_id[str(point.id)] = point

        def query_points(self, *, query: list[float], limit: int, query_filter: FakeFilter, **kwargs) -> FakeQueryResponse:
            doc_id = _doc_id_from_filter(query_filter)
            scored = []
            for point in points_by_id.values():
                if point.payload.get("doc_id") != doc_id:
                    continue
                scored.append(FakeScoredPoint(point.payload, _cosine_similarity(query, point.vector)))
            scored.sort(key=lambda item: item.score, reverse=True)
            return FakeQueryResponse(scored[:limit])

        def delete(self, *, points_selector, **kwargs) -> None:
            if isinstance(points_selector, list):
                for point_id in points_selector:
                    points_by_id.pop(str(point_id), None)
                return
            doc_id = _doc_id_from_filter(points_selector)
            for point_id, point in list(points_by_id.items()):
                if point.payload.get("doc_id") == doc_id:
                    points_by_id.pop(point_id, None)

        def delete_collection(self, name: str) -> None:
            points_by_id.clear()

    monkeypatch.setattr(qdrant_store, "QdrantClient", FakeClient)
    monkeypatch.setattr(qdrant_store, "Distance", FakeDistance)
    monkeypatch.setattr(qdrant_store, "PayloadSchemaType", FakePayloadSchemaType)
    monkeypatch.setattr(qdrant_store, "VectorParams", FakeVectorParams)
    monkeypatch.setattr(qdrant_store, "MatchValue", FakeMatchValue)
    monkeypatch.setattr(qdrant_store, "FieldCondition", FakeFieldCondition)
    monkeypatch.setattr(qdrant_store, "Filter", FakeFilter)
    monkeypatch.setattr(qdrant_store, "PointStruct", FakePointStruct)


def _doc_id_from_filter(query_filter) -> str | None:
    for condition in getattr(query_filter, "must", []):
        if getattr(condition, "key", None) == "doc_id":
            return getattr(getattr(condition, "match", None), "value", None)
    return None


def _cosine_similarity(left: list[float], right: list[float]) -> float:
    if not left or not right or len(left) != len(right):
        return 0.0
    numerator = sum(a * b for a, b in zip(left, right, strict=True))
    left_norm = math.sqrt(sum(value * value for value in left))
    right_norm = math.sqrt(sum(value * value for value in right))
    if left_norm == 0 or right_norm == 0:
        return 0.0
    return numerator / (left_norm * right_norm)


def create_document(
    session_factory: sessionmaker,
    *,
    display_name: str = "测试文档",
    file_name: str = "test.pdf",
    storage_path: str = "D:/tmp/test.pdf",
    file_url: str = "/api/documents/doc_test/content",
    parse_status: str = "ingested",
    total_pages: int = 1,
    metadata: dict[str, object] | None = None,
):
    from backend.app.infrastructure.db.models import Document

    with session_factory() as db:
        document = Document(
            display_name=display_name,
            file_name=file_name,
            storage_path=storage_path,
            file_url=file_url,
            file_size=0,
            total_pages=total_pages,
            file_hash="hash",
            parse_status=parse_status,
            metadata_json=json.dumps(metadata or {}, ensure_ascii=False),
        )
        db.add(document)
        db.commit()
        db.refresh(document)
        return document

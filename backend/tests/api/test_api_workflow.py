from __future__ import annotations

import json
from pathlib import Path

import pymupdf
import pytest
from sqlalchemy import select

from backend.app.infrastructure.db.models import ConversationMemory, Document, DocumentChunk, DocumentPage
from backend.tests.conftest import create_document


def build_pdf(path: Path, pages: list[str]) -> None:
    with pymupdf.open() as pdf:
        for text in pages:
            page = pdf.new_page()
            page.insert_textbox(pymupdf.Rect(36, 36, 560, 760), text)
        pdf.save(path)


def parse_sse_events(body: str) -> list[tuple[str, dict[str, object]]]:
    events: list[tuple[str, dict[str, object]]] = []
    event_name: str | None = None
    data_lines: list[str] = []

    for line in body.splitlines():
        if not line:
            if event_name and data_lines:
                events.append((event_name, json.loads("\n".join(data_lines))))
            event_name = None
            data_lines = []
            continue

        if line.startswith("event: "):
            event_name = line.removeprefix("event: ").strip()
        elif line.startswith("data: "):
            data_lines.append(line.removeprefix("data: ").strip())

    if event_name and data_lines:
        events.append((event_name, json.loads("\n".join(data_lines))))

    return events


def get_sse_payloads(body: str, event_name: str) -> list[dict[str, object]]:
    return [payload for current_event, payload in parse_sse_events(body) if current_event == event_name]


def stream_text(body: str) -> str:
    return "".join(str(payload["content"]) for payload in get_sse_payloads(body, "delta"))


def test_health_check(client) -> None:
    test_client, _ = client
    response = test_client.get("/api/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_session_crud_and_clear(client) -> None:
    test_client, session_factory = client
    document = create_document(session_factory, metadata={"page_count": 12}, storage_path="D:/tmp/reference.pdf")

    response = test_client.post("/api/sessions", json={"title": "Initial session", "active_document_id": document.id})
    assert response.status_code == 201
    session_id = response.json()["id"]
    assert response.json()["message_count"] == 0
    assert response.json()["active_document"]["id"] == document.id

    response = test_client.patch(f"/api/sessions/{session_id}", json={"title": "Renamed session", "is_pinned": True})
    assert response.status_code == 200
    assert response.json()["title"] == "Renamed session"
    assert response.json()["is_pinned"] is True

    response = test_client.get("/api/sessions", params={"search": "Renamed"})
    assert response.status_code == 200
    assert len(response.json()) == 1

    response = test_client.delete(f"/api/sessions/{session_id}")
    assert response.status_code == 204

    test_client.post("/api/sessions", json={})
    test_client.post("/api/sessions", json={})
    response = test_client.delete("/api/sessions")
    assert response.status_code == 200
    assert response.json()["deleted_count"] == 2


def test_document_upload_ingest_preview_and_delete(client, tmp_path: Path) -> None:
    test_client, _ = client
    pdf_path = tmp_path / "sample.pdf"
    build_pdf(
        pdf_path,
        [
            "Page one explains protocol layering and network architecture.",
            "Page two explains virtual memory and demand paging.",
        ],
    )

    response = test_client.post(
        "/api/documents/upload",
        files={"file": ("sample.pdf", pdf_path.read_bytes(), "application/pdf")},
        data={"display_name": "Uploaded document"},
    )
    assert response.status_code == 201
    document = response.json()
    assert document["display_name"] == "Uploaded document"
    assert document["parse_status"] == "registered"

    response = test_client.post(f"/api/documents/{document['id']}/ingest", json={"force_reingest": True})
    assert response.status_code == 200
    assert response.json()["status"] == "ingested"
    assert response.json()["page_count"] == 2
    assert response.json()["parsed_page_count"] == 2

    response = test_client.get(f"/api/documents/{document['id']}/preview", params={"page_number": 2})
    assert response.status_code == 200
    assert response.json()["default_page"] == 2
    assert "virtual memory" in response.json()["page_text"].lower()

    response = test_client.get(f"/api/documents/{document['id']}/content")
    assert response.status_code == 200
    assert response.headers["content-type"] == "application/pdf"
    assert response.content.startswith(b"%PDF")

    response = test_client.delete(f"/api/documents/{document['id']}")
    assert response.status_code == 204


def test_ingest_preserves_page_cache_and_skips_blank_pages(client, tmp_path: Path) -> None:
    test_client, session_factory = client
    pdf_path = tmp_path / "offsets.pdf"
    build_pdf(
        pdf_path,
        [
            "Page one explains alpha beta gamma relationships in the architecture.",
            "",
            "Page three describes delta epsilon zeta in detail for the retrieval layer.",
        ],
    )

    upload_response = test_client.post(
        "/api/documents/upload",
        files={"file": ("offsets.pdf", pdf_path.read_bytes(), "application/pdf")},
        data={"display_name": "Offsets"},
    )
    document_id = upload_response.json()["id"]

    ingest_response = test_client.post(f"/api/documents/{document_id}/ingest", json={"force_reingest": True})
    assert ingest_response.status_code == 200
    assert ingest_response.json()["page_count"] == 3
    assert ingest_response.json()["parsed_page_count"] == 2

    preview_response = test_client.get(f"/api/documents/{document_id}/preview", params={"page_number": 2})
    assert preview_response.status_code == 200
    assert preview_response.json()["page_text"] == ""

    with session_factory() as db:
        document = db.get(Document, document_id)
        assert document is not None
        assert document.total_pages == 3

        pages = db.scalars(
            select(DocumentPage)
            .where(DocumentPage.doc_id == document_id)
            .order_by(DocumentPage.page_number)
        ).all()
        assert len(pages) == 3
        assert pages[1].page_number == 2
        assert pages[1].page_text == ""
        assert pages[1].text_length == 0

        page_by_number = {page.page_number: page for page in pages}
        chunks = db.scalars(
            select(DocumentChunk)
            .where(DocumentChunk.doc_id == document_id)
            .order_by(DocumentChunk.page_num, DocumentChunk.chunk_index)
        ).all()
        assert chunks
        assert all(chunk.page_num != 2 for chunk in chunks)
        assert all(chunk.text_content in page_by_number[chunk.page_num].page_text for chunk in chunks)

    session_response = test_client.post("/api/sessions", json={"active_document_id": document_id})
    session_id = session_response.json()["id"]
    stream_response = test_client.post(
        "/api/chat/stream",
        json={
            "session_id": session_id,
            "question": "Which page mentions delta epsilon zeta?",
            "document_id": document_id,
        },
    )
    assert stream_response.status_code == 200
    reference_payloads = get_sse_payloads(stream_response.text, "references")
    assert len(reference_payloads) == 1
    reference = reference_payloads[0]["items"][0]
    assert reference["pages"] == [3]
    assert "delta epsilon zeta" in reference["preview_text"].lower()


def test_chat_stream_returns_page_references(client, tmp_path: Path) -> None:
    test_client, _ = client
    pdf_path = tmp_path / "chat.pdf"
    build_pdf(
        pdf_path,
        [
            "Page one is a general overview of the market analysis report.",
            "Page two lists key trends: ecommerce growth, renewable energy investment, and changing consumer preferences.",
        ],
    )

    upload_response = test_client.post(
        "/api/documents/upload",
        files={"file": ("chat.pdf", pdf_path.read_bytes(), "application/pdf")},
        data={"display_name": "Market Analysis"},
    )
    document_id = upload_response.json()["id"]
    test_client.post(f"/api/documents/{document_id}/ingest", json={"force_reingest": True})

    session_response = test_client.post("/api/sessions", json={"active_document_id": document_id})
    session_id = session_response.json()["id"]

    direct_response = test_client.post(
        "/api/chat/stream",
        json={"session_id": session_id, "question": "hello", "document_id": document_id},
    )
    assert direct_response.status_code == 200
    direct_meta = get_sse_payloads(direct_response.text, "meta")[0]
    assert direct_meta["intent"] == "Direct_Answer"
    assert get_sse_payloads(direct_response.text, "references") == []
    assert stream_text(direct_response.text)

    rag_response = test_client.post(
        "/api/chat/stream",
        json={
            "session_id": session_id,
            "question": "Which page mentions ecommerce growth and renewable energy investment?",
            "document_id": document_id,
        },
    )
    assert rag_response.status_code == 200
    rag_meta = get_sse_payloads(rag_response.text, "meta")[0]
    rag_references = get_sse_payloads(rag_response.text, "references")[0]["items"]
    rag_end = get_sse_payloads(rag_response.text, "end")[0]
    assert rag_meta["intent"] == "RAG_Search"
    assert rag_references
    assert rag_references[0]["pages"] == [2]
    assert "ecommerce growth" in rag_references[0]["preview_text"].lower()
    assert rag_end["retrieval_trace"]["grounded"] is True

    stream_response = test_client.post(
        "/api/chat/stream",
        json={"session_id": session_id, "question": "Summarize the key trends again.", "document_id": document_id},
    )
    assert stream_response.status_code == 200
    assert "event: references" in stream_response.text
    assert "event: end" in stream_response.text

    session_detail = test_client.get(f"/api/sessions/{session_id}")
    assert session_detail.status_code == 200
    body = session_detail.json()
    assert body["messages"]
    assert "session_summary" not in body
    assert any(message["references"] for message in body["messages"] if message["role"] == "assistant")


def test_chat_stream_limits_references_to_top_three(client, tmp_path: Path) -> None:
    test_client, _ = client
    pdf_path = tmp_path / "top-three.pdf"
    build_pdf(
        pdf_path,
        [
            "Shared topic alpha appears on page one for ranking coverage.",
            "Shared topic alpha appears on page two for ranking coverage.",
            "Shared topic alpha appears on page three for ranking coverage.",
            "Shared topic alpha appears on page four for ranking coverage.",
            "Shared topic alpha appears on page five for ranking coverage.",
        ],
    )

    upload_response = test_client.post(
        "/api/documents/upload",
        files={"file": ("top-three.pdf", pdf_path.read_bytes(), "application/pdf")},
        data={"display_name": "Top Three Coverage"},
    )
    document_id = upload_response.json()["id"]
    test_client.post(f"/api/documents/{document_id}/ingest", json={"force_reingest": True})

    session_response = test_client.post("/api/sessions", json={"active_document_id": document_id})
    session_id = session_response.json()["id"]

    rag_response = test_client.post(
        "/api/chat/stream",
        json={
            "session_id": session_id,
            "question": "What does the shared topic alpha section say?",
            "document_id": document_id,
        },
    )
    assert rag_response.status_code == 200
    meta_payload = get_sse_payloads(rag_response.text, "meta")[0]
    references_payload = get_sse_payloads(rag_response.text, "references")[0]
    end_payload = get_sse_payloads(rag_response.text, "end")[0]
    assert meta_payload["intent"] == "RAG_Search"
    assert len(references_payload["items"]) == 3
    assert end_payload["retrieval_trace"]["retrieved_count"] == 3


def test_small_talk_after_rag_does_not_reuse_previous_context(client, tmp_path: Path) -> None:
    test_client, _ = client
    pdf_path = tmp_path / "followup.pdf"
    build_pdf(
        pdf_path,
        [
            "Page one introduces the system overview.",
            "Page two explains the retrieval pipeline and embedding flow.",
        ],
    )

    upload_response = test_client.post(
        "/api/documents/upload",
        files={"file": ("followup.pdf", pdf_path.read_bytes(), "application/pdf")},
        data={"display_name": "Followup Test"},
    )
    document_id = upload_response.json()["id"]
    test_client.post(f"/api/documents/{document_id}/ingest", json={"force_reingest": True})

    session_response = test_client.post("/api/sessions", json={"active_document_id": document_id})
    session_id = session_response.json()["id"]

    rag_response = test_client.post(
        "/api/chat/stream",
        json={
            "session_id": session_id,
            "question": "Which page explains the retrieval pipeline?",
            "document_id": document_id,
        },
    )
    assert rag_response.status_code == 200
    assert get_sse_payloads(rag_response.text, "meta")[0]["intent"] == "RAG_Search"

    greeting_response = test_client.post(
        "/api/chat/stream",
        json={"session_id": session_id, "question": "你好", "document_id": document_id},
    )
    assert greeting_response.status_code == 200
    greeting_meta = get_sse_payloads(greeting_response.text, "meta")[0]
    assert greeting_meta["intent"] == "Direct_Answer"
    assert get_sse_payloads(greeting_response.text, "references") == []
    assert greeting_meta["rewritten_question"] == "你好"


def test_followup_uses_memory_for_rewrite_but_retrieves_pdf_evidence(client, tmp_path: Path) -> None:
    test_client, session_factory = client
    pdf_path = tmp_path / "memory-followup.pdf"
    build_pdf(
        pdf_path,
        [
            "Page one explains the Vue Vite framework. Vue Vite framework advantages include fast startup and modular development.",
            "Page two explains the backend retrieval pipeline and embedding search.",
        ],
    )

    upload_response = test_client.post(
        "/api/documents/upload",
        files={"file": ("memory-followup.pdf", pdf_path.read_bytes(), "application/pdf")},
        data={"display_name": "Memory Followup"},
    )
    document_id = upload_response.json()["id"]
    test_client.post(f"/api/documents/{document_id}/ingest", json={"force_reingest": True})

    session_response = test_client.post("/api/sessions", json={"active_document_id": document_id})
    session_id = session_response.json()["id"]

    first_response = test_client.post(
        "/api/chat/stream",
        json={
            "session_id": session_id,
            "question": "Which page explains the Vue Vite framework?",
            "document_id": document_id,
        },
    )
    assert first_response.status_code == 200
    assert get_sse_payloads(first_response.text, "references")[0]["items"][0]["pages"] == [1]

    with session_factory() as db:
        memories = db.scalars(select(ConversationMemory).where(ConversationMemory.session_id == session_id)).all()
        assert len(memories) == 1

    followup_response = test_client.post(
        "/api/chat/stream",
        json={
            "session_id": session_id,
            "question": "What advantages does it mention?",
            "document_id": document_id,
        },
    )
    assert followup_response.status_code == 200
    followup_meta = get_sse_payloads(followup_response.text, "meta")[0]
    followup_references = get_sse_payloads(followup_response.text, "references")[0]["items"]
    followup_end = get_sse_payloads(followup_response.text, "end")[0]

    assert followup_meta["intent"] == "RAG_Search"
    assert "Vue Vite" in followup_meta["rewritten_question"]
    assert followup_references[0]["pages"] == [1]
    assert followup_end["retrieval_trace"]["memory_hit_count"] == 1
    assert followup_end["retrieval_trace"]["rewrite_used_memory"] is True
    assert followup_end["retrieval_trace"]["selected_memory_ids"]


def test_ambiguous_followup_returns_clarification_without_retrieval(client, tmp_path: Path) -> None:
    test_client, _ = client
    pdf_path = tmp_path / "ambiguous-followup.pdf"
    build_pdf(
        pdf_path,
        [
            "Page one explains the frontend framework. The frontend framework uses Vue Vite.",
            "Page two explains the backend retrieval pipeline. The backend retrieval pipeline uses embeddings.",
        ],
    )

    upload_response = test_client.post(
        "/api/documents/upload",
        files={"file": ("ambiguous-followup.pdf", pdf_path.read_bytes(), "application/pdf")},
        data={"display_name": "Ambiguous Followup"},
    )
    document_id = upload_response.json()["id"]
    test_client.post(f"/api/documents/{document_id}/ingest", json={"force_reingest": True})

    session_response = test_client.post("/api/sessions", json={"active_document_id": document_id})
    session_id = session_response.json()["id"]

    first_response = test_client.post(
        "/api/chat/stream",
        json={
            "session_id": session_id,
            "question": "Which page explains the frontend framework?",
            "document_id": document_id,
        },
    )
    second_response = test_client.post(
        "/api/chat/stream",
        json={
            "session_id": session_id,
            "question": "Which page explains the backend retrieval pipeline?",
            "document_id": document_id,
        },
    )
    assert first_response.status_code == 200
    assert second_response.status_code == 200

    ambiguous_response = test_client.post(
        "/api/chat/stream",
        json={"session_id": session_id, "question": "它有什么优点？", "document_id": document_id},
    )
    assert ambiguous_response.status_code == 200
    assert get_sse_payloads(ambiguous_response.text, "references") == []
    assert "你这里指的是" in stream_text(ambiguous_response.text)
    end_payload = get_sse_payloads(ambiguous_response.text, "end")[0]
    assert end_payload["retrieval_trace"]["memory_ambiguous"] is True
    assert end_payload["retrieval_trace"]["retrieved_count"] == 0


def test_stream_chat_uses_model_stream_output(client, monkeypatch: pytest.MonkeyPatch) -> None:
    test_client, _ = client

    from backend.app.infrastructure.llm.chat_model import ChatModelProvider

    monkeypatch.setattr(ChatModelProvider, "complete", lambda self, *args, **kwargs: None)
    monkeypatch.setattr(ChatModelProvider, "stream", lambda self, *args, **kwargs: iter(["真", "流", "式"]))

    session_response = test_client.post("/api/sessions", json={})
    session_id = session_response.json()["id"]

    stream_response = test_client.post(
        "/api/chat/stream",
        json={"session_id": session_id, "question": "hello"},
    )
    assert stream_response.status_code == 200
    assert '"content": "真"' in stream_response.text
    assert '"content": "流"' in stream_response.text
    assert '"content": "式"' in stream_response.text

    session_detail = test_client.get(f"/api/sessions/{session_id}")
    assert session_detail.status_code == 200
    assistant_messages = [message for message in session_detail.json()["messages"] if message["role"] == "assistant"]
    assert assistant_messages
    assert assistant_messages[-1]["content"] == "真流式"


def test_chat_stream_rejects_blank_questions(client) -> None:
    test_client, _ = client
    session_response = test_client.post("/api/sessions", json={})
    session_id = session_response.json()["id"]

    response = test_client.post(
        "/api/chat/stream",
        json={"session_id": session_id, "question": "   "},
    )

    assert response.status_code == 422


def test_out_of_scope_plan_skips_retrieval_and_returns_direct_answer(
    client,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    test_client, session_factory = client
    document = create_document(session_factory, storage_path="D:/tmp/reference.pdf")

    from backend.app.application.chat import query_planner as query_planner_module
    from backend.app.application.chat.query_planner import QueryPlan
    from backend.app.infrastructure.retrieval import pipeline as retrieval_pipeline_module

    monkeypatch.setattr(
        query_planner_module.QueryPlanner,
        "plan",
        lambda self, question, has_active_document: QueryPlan("out_of_scope", True, True, True, 0.9, "forced"),
    )
    monkeypatch.setattr(
        retrieval_pipeline_module.RetrievalPipeline,
        "retrieve",
        lambda self, document_id, query: (_ for _ in ()).throw(AssertionError("retrieval should not run")),
    )

    session_response = test_client.post("/api/sessions", json={"active_document_id": document.id})
    session_id = session_response.json()["id"]

    response = test_client.post(
        "/api/chat/stream",
        json={"session_id": session_id, "question": "Tell me a joke", "document_id": document.id},
    )

    assert response.status_code == 200
    assert get_sse_payloads(response.text, "references") == []
    assert get_sse_payloads(response.text, "meta")[0]["intent"] == "Direct_Answer"
    assert "超出" in stream_text(response.text)


def test_qdrant_upsert_creates_doc_id_payload_index(monkeypatch: pytest.MonkeyPatch) -> None:
    from backend.app.core.config import Settings
    from backend.app.infrastructure.vector import qdrant_store as qdrant_module

    calls: list[tuple[str, object]] = []
    collection_exists = False

    class FakeUnexpectedResponse(Exception):
        def __init__(self, status_code: int) -> None:
            super().__init__(f"status {status_code}")
            self.status_code = status_code

    class FakeClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def get_collection(self, name: str) -> None:
            if not collection_exists:
                raise qdrant_module.UnexpectedResponse(404)

        def recreate_collection(self, **kwargs) -> None:
            nonlocal collection_exists
            collection_exists = True
            calls.append(("recreate_collection", kwargs))

        def create_payload_index(self, **kwargs) -> None:
            calls.append(("create_payload_index", kwargs))

        def upsert(self, **kwargs) -> None:
            calls.append(("upsert", kwargs))

    monkeypatch.setattr(qdrant_module, "QdrantClient", FakeClient)
    monkeypatch.setattr(qdrant_module, "UnexpectedResponse", FakeUnexpectedResponse, raising=False)
    monkeypatch.setattr(qdrant_module, "Distance", type("FakeDistance", (), {"COSINE": "cosine"}))
    monkeypatch.setattr(
        qdrant_module,
        "VectorParams",
        type("FakeVectorParams", (), {"__init__": lambda self, size, distance: None}),
    )
    monkeypatch.setattr(
        qdrant_module,
        "PointStruct",
        type("FakePointStruct", (), {"__init__": lambda self, id, vector, payload: None}),
    )
    monkeypatch.setattr(qdrant_module, "PayloadSchemaType", type("FakePayloadSchemaType", (), {"KEYWORD": "keyword"}))

    gateway = qdrant_module.QdrantGateway(Settings(qdrant_url="http://qdrant.test"))
    points = [
        qdrant_module.VectorPoint(
            id="550e8400-e29b-41d4-a716-446655440000",
            vector=[0.1, 0.2],
            payload={"chunk_id": "chunk-1", "doc_id": "doc-1"},
        )
    ]

    assert gateway.upsert(points) is True
    assert gateway.upsert(points) is True

    create_index_calls = [payload for name, payload in calls if name == "create_payload_index"]
    assert len(create_index_calls) == 1
    assert create_index_calls[0]["field_name"] == "doc_id"


def test_qdrant_upsert_does_not_recreate_collection_on_non_404_lookup_error(
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from backend.app.core.config import Settings
    from backend.app.infrastructure.vector import qdrant_store as qdrant_module

    calls: list[tuple[str, object]] = []

    class FakeUnexpectedResponse(Exception):
        def __init__(self, status_code: int) -> None:
            super().__init__(f"status {status_code}")
            self.status_code = status_code

    class FakeClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def get_collection(self, name: str) -> None:
            raise qdrant_module.UnexpectedResponse(500)

        def recreate_collection(self, **kwargs) -> None:
            calls.append(("recreate_collection", kwargs))

    monkeypatch.setattr(qdrant_module, "QdrantClient", FakeClient)
    monkeypatch.setattr(qdrant_module, "UnexpectedResponse", FakeUnexpectedResponse, raising=False)
    monkeypatch.setattr(qdrant_module, "Distance", type("FakeDistance", (), {"COSINE": "cosine"}))
    monkeypatch.setattr(
        qdrant_module,
        "VectorParams",
        type("FakeVectorParams", (), {"__init__": lambda self, size, distance: None}),
    )
    monkeypatch.setattr(
        qdrant_module,
        "PointStruct",
        type("FakePointStruct", (), {"__init__": lambda self, id, vector, payload: None}),
    )

    gateway = qdrant_module.QdrantGateway(Settings(qdrant_url="http://qdrant.test"))
    points = [
        qdrant_module.VectorPoint(
            id="550e8400-e29b-41d4-a716-446655440000",
            vector=[0.1, 0.2],
            payload={"chunk_id": "chunk-1", "doc_id": "doc-1"},
        )
    ]

    with pytest.raises(qdrant_module.QdrantGatewayError, match="status 500"):
        gateway.upsert(points)

    assert [name for name, _ in calls if name == "recreate_collection"] == []


def test_qdrant_reset_collection_deletes_collection(monkeypatch: pytest.MonkeyPatch) -> None:
    from backend.app.core.config import Settings
    from backend.app.infrastructure.vector import qdrant_store as qdrant_module

    calls: list[tuple[str, object]] = []

    class FakeClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def delete_collection(self, name: str) -> None:
            calls.append(("delete_collection", name))

    monkeypatch.setattr(qdrant_module, "QdrantClient", FakeClient)

    gateway = qdrant_module.QdrantGateway(Settings(qdrant_url="http://qdrant.test"))
    assert gateway.reset_collection() is True
    assert calls == [("delete_collection", Settings().qdrant_collection_name)]


def test_qdrant_gateway_is_unavailable_without_url() -> None:
    from backend.app.core.config import Settings
    from backend.app.infrastructure.vector.qdrant_store import QdrantGateway

    gateway = QdrantGateway(Settings(qdrant_url=""))
    assert gateway.available is False


def test_qdrant_upsert_raises_gateway_error(monkeypatch: pytest.MonkeyPatch) -> None:
    from backend.app.core.config import Settings
    from backend.app.infrastructure.vector import qdrant_store as qdrant_module

    class FakeClient:
        def __init__(self, *args, **kwargs) -> None:
            pass

        def get_collection(self, name: str) -> None:
            return None

        def create_payload_index(self, **kwargs) -> None:
            return None

        def upsert(self, **kwargs) -> None:
            raise RuntimeError("invalid point id")

    monkeypatch.setattr(qdrant_module, "QdrantClient", FakeClient)
    monkeypatch.setattr(qdrant_module, "Distance", type("FakeDistance", (), {"COSINE": "cosine"}))
    monkeypatch.setattr(
        qdrant_module,
        "VectorParams",
        type("FakeVectorParams", (), {"__init__": lambda self, size, distance: None}),
    )
    monkeypatch.setattr(
        qdrant_module,
        "PointStruct",
        type("FakePointStruct", (), {"__init__": lambda self, id, vector, payload: None}),
    )
    monkeypatch.setattr(qdrant_module, "PayloadSchemaType", type("FakePayloadSchemaType", (), {"KEYWORD": "keyword"}))

    gateway = qdrant_module.QdrantGateway(Settings(qdrant_url="http://qdrant.test"))
    points = [
        qdrant_module.VectorPoint(
            id="550e8400-e29b-41d4-a716-446655440000",
            vector=[0.1, 0.2],
            payload={"chunk_id": "chunk-1", "doc_id": "doc-1"},
        )
    ]

    with pytest.raises(qdrant_module.QdrantGatewayError, match="invalid point id"):
        gateway.upsert(points)


def test_ingest_uses_uuid_point_ids_for_qdrant(client, tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    from uuid import UUID

    from backend.app.api import deps as deps_module
    from backend.app.infrastructure.db.models import DocumentChunk

    captured_points = []

    class FakeGateway:
        def __init__(self, settings) -> None:
            self.available = True

        def upsert(self, points):
            captured_points.extend(points)
            return True

        def delete_document(self, document_id: str) -> None:
            return None

    monkeypatch.setattr(deps_module, "QdrantGateway", FakeGateway)

    test_client, session_factory = client
    pdf_path = tmp_path / "qdrant-point-id.pdf"
    build_pdf(pdf_path, ["Vector storage should use UUID point ids while preserving chunk ids in payload."])

    upload_response = test_client.post(
        "/api/documents/upload",
        files={"file": ("qdrant-point-id.pdf", pdf_path.read_bytes(), "application/pdf")},
        data={"display_name": "Qdrant UUID"},
    )
    document_id = upload_response.json()["id"]

    ingest_response = test_client.post(f"/api/documents/{document_id}/ingest", json={"force_reingest": True})
    assert ingest_response.status_code == 200
    assert ingest_response.json()["vector_store"] == "qdrant"
    assert captured_points

    with session_factory() as db:
        rows = db.scalars(select(DocumentChunk).where(DocumentChunk.doc_id == document_id)).all()
        row_by_chunk_id = {row.chunk_id: row for row in rows}

    for point in captured_points:
        UUID(point.id)
        assert point.payload["chunk_id"] != point.id
        assert row_by_chunk_id[point.payload["chunk_id"]].vector_store_id == point.id


def test_ingest_returns_502_when_qdrant_upsert_fails(
    client,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    from backend.app.api import deps as deps_module
    from backend.app.infrastructure.db.models import Document, DocumentChunk, DocumentPage
    from backend.app.infrastructure.vector.qdrant_store import QdrantGatewayError

    class FakeGateway:
        def __init__(self, settings) -> None:
            self.available = True

        def upsert(self, points):
            raise QdrantGatewayError("invalid point id")

        def delete_document(self, document_id: str) -> None:
            return None

    monkeypatch.setattr(deps_module, "QdrantGateway", FakeGateway)

    test_client, session_factory = client
    pdf_path = tmp_path / "qdrant-failure.pdf"
    build_pdf(pdf_path, ["This ingest should fail loudly when Qdrant rejects the upsert."])

    upload_response = test_client.post(
        "/api/documents/upload",
        files={"file": ("qdrant-failure.pdf", pdf_path.read_bytes(), "application/pdf")},
        data={"display_name": "Qdrant Failure"},
    )
    document_id = upload_response.json()["id"]

    ingest_response = test_client.post(f"/api/documents/{document_id}/ingest", json={"force_reingest": True})
    assert ingest_response.status_code == 502
    assert "Qdrant upsert failed" in ingest_response.json()["detail"]

    with session_factory() as db:
        document = db.get(Document, document_id)
        assert document is not None
        assert document.parse_status == "failed"
        metadata = json.loads(document.metadata_json or "{}")
        assert metadata["vector_store_status"] == "failed"
        assert metadata["vector_store_error"] == "invalid point id"
        assert db.scalars(select(DocumentChunk).where(DocumentChunk.doc_id == document_id)).all() == []
        assert db.scalars(select(DocumentPage).where(DocumentPage.doc_id == document_id)).all() == []

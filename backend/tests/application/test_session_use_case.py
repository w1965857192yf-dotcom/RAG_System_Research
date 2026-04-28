from __future__ import annotations

from dataclasses import dataclass

from backend.app.application.sessions.service import SessionService
from backend.app.domain.documents.types import DocumentSnapshot
from backend.app.schemas.session import SessionCreateRequest, SessionUpdateRequest
from backend.tests.conftest import create_document


def test_session_service_creates_session_with_preferred_document(client) -> None:
    _, session_factory = client
    document = create_document(session_factory, display_name="Preferred PDF")

    with session_factory() as db:
        created = SessionService(db).create_session(SessionCreateRequest())

        assert created.active_document_id == document.id
        assert created.active_document is not None
        assert created.active_document.display_name == "Preferred PDF"


def test_session_service_returns_none_for_missing_session(client) -> None:
    _, session_factory = client

    with session_factory() as db:
        assert SessionService(db).get_session_detail("missing-session") is None


@dataclass
class StubDocumentRepository:
    preferred_document: DocumentSnapshot | None
    existing_document: DocumentSnapshot | None
    preferred_calls: int = 0
    get_calls: list[str] | None = None

    def __post_init__(self) -> None:
        if self.get_calls is None:
            self.get_calls = []

    def get_preferred(self) -> DocumentSnapshot | None:
        self.preferred_calls += 1
        return self.preferred_document

    def get(self, document_id: str) -> DocumentSnapshot | None:
        self.get_calls.append(document_id)
        if self.existing_document and self.existing_document.id == document_id:
            return self.existing_document
        return None


def test_session_service_uses_injected_document_repository_for_selection_and_validation(client) -> None:
    _, session_factory = client
    document = create_document(session_factory, display_name="Injected Repo PDF")
    snapshot = DocumentSnapshot(
        id=document.id,
        display_name=document.display_name,
        file_name=document.file_name,
        storage_path=document.storage_path,
        file_url=document.file_url,
        total_pages=document.total_pages,
        file_hash=document.file_hash,
        parse_status=document.parse_status,
        metadata_json=document.metadata_json,
    )
    repository = StubDocumentRepository(preferred_document=snapshot, existing_document=snapshot)

    with session_factory() as db:
        service = SessionService(db, documents=repository)
        created = service.create_session(SessionCreateRequest())
        updated = service.update_session(created.id, SessionUpdateRequest(active_document_id=document.id))

        assert created.active_document_id == document.id
        assert repository.preferred_calls == 1
        assert repository.get_calls == [document.id]
        assert updated is not None
        assert updated.active_document_id == document.id

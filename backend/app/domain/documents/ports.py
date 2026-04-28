from __future__ import annotations

from typing import Protocol

from backend.app.domain.documents.types import DocumentSnapshot


class DocumentRepositoryPort(Protocol):
    def get(self, document_id: str) -> DocumentSnapshot | None:
        ...

    def get_preferred(self) -> DocumentSnapshot | None:
        ...

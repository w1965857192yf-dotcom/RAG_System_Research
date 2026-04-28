from __future__ import annotations

import pytest

from backend.app.core.errors import ConflictError
from backend.app.domain.documents.rules import ensure_preview_available


def test_preview_is_available_after_ingest() -> None:
    ensure_preview_available("ingested")


@pytest.mark.parametrize("status", ["registered", "processing", "failed"])
def test_preview_requires_ingested_document(status: str) -> None:
    with pytest.raises(ConflictError):
        ensure_preview_available(status)

from __future__ import annotations

from backend.app.core.errors import ConflictError


def ensure_preview_available(parse_status: str) -> None:
    if parse_status != "ingested":
        raise ConflictError("Document pages are not available until ingest completes.")

from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class DocumentSnapshot:
    id: str
    display_name: str
    file_name: str
    storage_path: str
    file_url: str
    total_pages: int | None
    file_hash: str
    parse_status: str
    metadata_json: str | None = None

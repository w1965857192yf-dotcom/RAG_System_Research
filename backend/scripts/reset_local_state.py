from __future__ import annotations

import argparse
import re
import shutil
from pathlib import Path

from backend.app.application.documents.service import DocumentService
from backend.app.core.config import get_settings
from backend.app.infrastructure.db.base import Base
from backend.app.infrastructure.db.models import Document
from backend.app.infrastructure.db.session import SessionLocal, engine
from backend.app.infrastructure.vector.qdrant_store import QdrantGateway
from backend.app.schemas.document import DocumentIngestRequest

UUID_FILE_PREFIX = re.compile(r"^[0-9a-f]{32}_(.+)$", re.IGNORECASE)


def resolve_sqlite_path(database_url: str) -> Path:
    sqlite_prefix = "sqlite:///"
    if not database_url.startswith(sqlite_prefix):
        raise ValueError("reset_local_state currently supports only sqlite database URLs.")
    raw_path = database_url.removeprefix(sqlite_prefix)
    db_path = Path(raw_path)
    if not db_path.is_absolute():
        db_path = Path.cwd() / db_path
    return db_path.resolve()


def derive_original_file_name(path: Path) -> str:
    match = UUID_FILE_PREFIX.match(path.name)
    return match.group(1) if match else path.name


def recreate_sqlite_database() -> None:
    settings = get_settings()
    db_path = resolve_sqlite_path(settings.database_url)
    engine.dispose()
    if db_path.exists():
        try:
            db_path.unlink()
        except PermissionError:
            Base.metadata.drop_all(bind=engine)
    db_path.parent.mkdir(parents=True, exist_ok=True)
    Base.metadata.create_all(bind=engine)


def clear_manifest_directory() -> None:
    settings = get_settings()
    manifest_dir = Path(settings.manifest_dir).resolve()
    if manifest_dir.exists():
        shutil.rmtree(manifest_dir)
    manifest_dir.mkdir(parents=True, exist_ok=True)


def reset_vector_collection() -> bool:
    settings = get_settings()
    return QdrantGateway(settings).reset_collection()


def register_existing_documents() -> tuple[int, int]:
    settings = get_settings()
    source_dir = Path(settings.source_docs_dir).resolve()
    source_dir.mkdir(parents=True, exist_ok=True)
    stored_pdfs = sorted(path for path in source_dir.rglob("*.pdf") if path.is_file())

    registered = 0
    ingested = 0
    for pdf_path in stored_pdfs:
        original_file_name = derive_original_file_name(pdf_path)
        display_name = Path(original_file_name).stem
        with SessionLocal() as db:
            document = Document(
                display_name=display_name,
                file_name=original_file_name,
                storage_path=str(pdf_path),
                file_url="",
                file_size=pdf_path.stat().st_size,
                file_hash=DocumentService._sha256(pdf_path),
                parse_status="registered",
                metadata_json='{"restored": true}',
            )
            db.add(document)
            db.flush()
            document.file_url = f"/api/documents/{document.id}/content"
            db.commit()
            db.refresh(document)
            registered += 1

            DocumentService(db, settings).ingest_document(
                document.id,
                DocumentIngestRequest(force_reingest=True),
            )
            ingested += 1

    return registered, ingested


def reset_local_state(*, reingest: bool = True) -> dict[str, int | bool]:
    recreate_sqlite_database()
    clear_manifest_directory()
    qdrant_reset = reset_vector_collection()
    registered = 0
    ingested = 0
    if reingest:
        registered, ingested = register_existing_documents()
    return {
        "qdrant_reset": qdrant_reset,
        "registered": registered,
        "ingested": ingested,
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Reset local SQLite/Qdrant state and optionally re-ingest source PDFs.")
    parser.add_argument(
        "--skip-reingest",
        action="store_true",
        help="Reset SQLite/manifests/Qdrant only, without recreating document rows from source_docs.",
    )
    args = parser.parse_args()
    result = reset_local_state(reingest=not args.skip_reingest)
    print(result)


if __name__ == "__main__":
    main()

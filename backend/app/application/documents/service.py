from __future__ import annotations

import json
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import BinaryIO, Protocol
from uuid import uuid4

from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.config import Settings, get_settings
from backend.app.core.errors import BadRequestError, ConflictError, NotFoundError, UpstreamServiceError
from backend.app.domain.documents.chunker import chunk_page_text
from backend.app.infrastructure.db.models import Document, DocumentChunk, DocumentPage
from backend.app.infrastructure.db.repositories.unit_of_work import SqlAlchemyUnitOfWork
from backend.app.schemas.document import (
    DocumentDetailResponse,
    DocumentIngestRequest,
    DocumentIngestResponse,
    DocumentSummaryResponse,
    DocumentUpdateRequest,
)
from backend.app.serializers.presenters import build_document_detail, build_document_summary


class UploadedFile(Protocol):
    filename: str | None
    file: BinaryIO


@dataclass(slots=True)
class VectorPoint:
    id: str
    vector: list[float]
    payload: dict[str, object]


class ParsedPage(Protocol):
    page_number: int
    page_label: str
    text: str


class PdfParserPort(Protocol):
    def __call__(self, source_path: Path) -> tuple[list[ParsedPage], str]:
        ...


class EmbeddingProviderPort(Protocol):
    @property
    def backend_name(self) -> str:
        ...

    def embed_texts(self, texts: list[str]) -> list[list[float]]:
        ...


class VectorStorePort(Protocol):
    available: bool

    def upsert(self, points: list[VectorPoint]) -> bool:
        ...

    def delete_document(self, document_id: str) -> None:
        ...


@dataclass(slots=True)
class DocumentIngestRollbackSnapshot:
    parse_status: str
    total_pages: int | None
    file_hash: str
    metadata_json: str | None


class DocumentService:
    def __init__(
        self,
        db: Session,
        *,
        embedding_provider: EmbeddingProviderPort,
        vector_store: VectorStorePort,
        parse_pdf: PdfParserPort,
        settings: Settings | None = None,
    ) -> None:
        self.db = db
        self.uow = SqlAlchemyUnitOfWork(db)
        self.settings = settings or get_settings()
        self.embedding_provider = embedding_provider
        self.vector_store = vector_store
        self.parse_pdf = parse_pdf

    def list_documents(self) -> list[DocumentSummaryResponse]:
        documents = self.uow.documents.list_documents()
        return [build_document_summary(item) for item in documents]

    def get_document_detail(self, document_id: str) -> DocumentDetailResponse:
        return build_document_detail(self._get_document(document_id))

    def get_preferred_document(self) -> Document | None:
        return self.uow.documents.get_preferred()

    def upload_document(self, upload_file: UploadedFile, display_name: str | None = None) -> DocumentSummaryResponse:
        if not upload_file.filename:
            raise BadRequestError("Missing file name")
        self._validate_pdf(upload_file.filename)

        managed_dir = Path(self.settings.source_docs_dir).resolve()
        managed_dir.mkdir(parents=True, exist_ok=True)
        safe_name = self._safe_file_name(upload_file.filename)
        stored_name = f"{uuid4().hex}_{safe_name}"
        target_path = managed_dir / stored_name

        with target_path.open("wb") as target:
            shutil.copyfileobj(upload_file.file, target)

        file_size = target_path.stat().st_size
        file_hash = self._sha256(target_path)
        document = Document(
            display_name=(display_name or Path(upload_file.filename).stem).strip() or Path(upload_file.filename).stem,
            file_name=upload_file.filename,
            storage_path=str(target_path),
            file_url="",
            file_size=file_size,
            file_hash=file_hash,
            parse_status="registered",
            metadata_json=json.dumps({"uploaded": True}, ensure_ascii=False),
        )
        self.uow.documents.add(document)
        self.uow.flush()
        document.file_url = f"/api/documents/{document.id}/content"
        self.uow.commit()
        self.uow.refresh(document)
        return build_document_summary(document)

    def update_document(self, document_id: str, payload: DocumentUpdateRequest) -> DocumentSummaryResponse:
        document = self._get_document(document_id)
        if "display_name" in payload.model_fields_set and payload.display_name is not None:
            document.display_name = payload.display_name.strip() or document.display_name
        self.uow.commit()
        self.uow.refresh(document)
        return build_document_summary(document)

    def ingest_document(self, document_id: str, payload: DocumentIngestRequest) -> DocumentIngestResponse:
        document = self._get_document(document_id)
        source_path = Path(document.storage_path).expanduser().resolve(strict=False)
        cached_ingest_exists = self.uow.documents.has_cached_ingest(document.id)
        previous_document = self._snapshot_document(document)
        previous_vector_ids = self._document_vector_ids(document.id) if payload.force_reingest else []
        if not source_path.exists():
            if cached_ingest_exists:
                raise BadRequestError("Source file not found")
            document.parse_status = "failed"
            self.uow.commit()
            raise BadRequestError("Source file not found")

        if cached_ingest_exists and not payload.force_reingest:
            raise ConflictError("Document has already been ingested. Use force_reingest to rebuild cached pages and chunks.")

        document.parse_status = "processing"
        self.uow.commit()

        total_pages = 0
        parsed_page_count = 0
        page_rows: list[DocumentPage] = []
        chunk_rows: list[DocumentChunk] = []
        vector_store_name = "unavailable"
        new_point_ids: list[str] = []
        recovery_metadata: dict[str, object] | None = None

        try:
            pages, file_hash = self.parse_pdf(source_path)
            total_pages = len(pages)
            parsed_page_count = sum(1 for page in pages if page.text.strip())
            if total_pages == 0:
                message = "No extractable text found. Scanned or image-only PDF is not supported."
                recovery_metadata = {"error": message}
                raise BadRequestError(message)

            page_rows = [
                DocumentPage(
                    doc_id=document.id,
                    page_number=page.page_number,
                    page_label=page.page_label,
                    page_text=page.text,
                    text_length=len(page.text),
                )
                for page in pages
            ]

            vector_points: list[VectorPoint] = []
            for page in pages:
                drafts = chunk_page_text(page.page_number, page.text, self.settings.chunk_size, self.settings.chunk_overlap)
                if not drafts:
                    continue
                embeddings = self.embedding_provider.embed_texts([draft.text for draft in drafts])
                for draft, embedding in zip(drafts, embeddings, strict=True):
                    chunk_id = f"{document.id[:12]}_p{page.page_number:03d}_c{draft.chunk_index:03d}"
                    vector_store_id = str(uuid4())
                    preview_text = self._build_preview_text(draft.text)
                    row = DocumentChunk(
                        chunk_id=chunk_id,
                        doc_id=document.id,
                        doc_name=document.display_name,
                        chunk_index=draft.chunk_index,
                        chunk_type="page",
                        text_content=draft.text,
                        text_length=len(draft.text),
                        page_num=page.page_number,
                        page_start=page.page_number,
                        page_end=page.page_number,
                        page_list_json=json.dumps([page.page_number], ensure_ascii=False),
                        default_page=page.page_number,
                        source_chunk_ids=None,
                        embedding_model=self.embedding_provider.backend_name,
                        vector_store_id=vector_store_id,
                        file_url=document.file_url,
                        start_char=draft.start_char,
                        end_char=draft.end_char,
                        status="ready",
                    )
                    chunk_rows.append(row)
                    new_point_ids.append(vector_store_id)
                    vector_points.append(
                        VectorPoint(
                            id=vector_store_id,
                            vector=embedding,
                            payload={
                                "chunk_id": chunk_id,
                                "doc_id": document.id,
                                "doc_name": document.display_name,
                                "chunk_type": "page",
                                "page_num": page.page_number,
                                "page_start": page.page_number,
                                "page_end": page.page_number,
                                "pages": [page.page_number],
                                "default_page": page.page_number,
                                "file_url": document.file_url,
                                "preview_text": preview_text,
                            },
                        )
                    )

            if self.vector_store.available and vector_points:
                try:
                    if self.vector_store.upsert(vector_points):
                        vector_store_name = "qdrant"
                except Exception as exc:
                    recovery_metadata = {
                        "page_count": total_pages,
                        "parsed_page_count": parsed_page_count,
                        "node_count": len(chunk_rows),
                        "chunk_size": self.settings.chunk_size,
                        "chunk_overlap": self.settings.chunk_overlap,
                        "embedding_backend": self.embedding_provider.backend_name,
                        "vector_store": "qdrant",
                        "vector_store_status": "failed",
                        "error": "Qdrant upsert failed.",
                        "vector_store_error": str(exc),
                    }
                    raise UpstreamServiceError(f"Qdrant upsert failed: {exc}") from exc

            if payload.force_reingest and cached_ingest_exists:
                self.uow.documents.delete_cached_ingest(document.id)

            self.uow.documents.add_pages_and_chunks(page_rows, chunk_rows)
            document.total_pages = total_pages
            document.file_hash = file_hash
            document.parse_status = "ingested"
            document.metadata_json = json.dumps(
                {
                    "page_count": total_pages,
                    "parsed_page_count": parsed_page_count,
                    "node_count": len(chunk_rows),
                    "chunk_size": self.settings.chunk_size,
                    "chunk_overlap": self.settings.chunk_overlap,
                    "embedding_backend": self.embedding_provider.backend_name,
                    "vector_store": vector_store_name,
                },
                ensure_ascii=False,
            )
            self.uow.commit()
        except Exception as exc:
            self.uow.rollback()
            self._delete_vector_points(new_point_ids)
            self._recover_document_after_ingest_failure(
                document=document,
                previous_document=previous_document,
                cached_ingest_exists=cached_ingest_exists,
                recovery_metadata=recovery_metadata,
                exc=exc,
            )
            raise

        if payload.force_reingest and previous_vector_ids:
            self._delete_vector_points(previous_vector_ids)

        manifest_dir = Path(self.settings.manifest_dir).resolve()
        manifest_dir.mkdir(parents=True, exist_ok=True)
        (manifest_dir / f"{document.id}.json").write_text(
            json.dumps(
                {
                    "document_id": document.id,
                    "page_count": total_pages,
                    "parsed_page_count": parsed_page_count,
                    "node_count": len(chunk_rows),
                    "chunk_size": self.settings.chunk_size,
                    "chunk_overlap": self.settings.chunk_overlap,
                },
                ensure_ascii=False,
                indent=2,
            ),
            encoding="utf-8",
        )

        return DocumentIngestResponse(
            document_id=document.id,
            status="ingested",
            page_count=total_pages,
            parsed_page_count=parsed_page_count,
            node_count=len(chunk_rows),
            chunk_size=self.settings.chunk_size,
            chunk_overlap=self.settings.chunk_overlap,
            vector_store=vector_store_name,
        )

    def delete_document(self, document_id: str) -> None:
        document = self._get_document(document_id)
        self.vector_store.delete_document(document.id)
        self.uow.documents.delete_cached_ingest(document.id)
        self.uow.documents.clear_active_document(document.id)

        manifest_path = Path(self.settings.manifest_dir).resolve() / f"{document.id}.json"
        if manifest_path.exists():
            manifest_path.unlink()

        file_path = Path(document.storage_path).expanduser().resolve(strict=False)
        source_dir = Path(self.settings.source_docs_dir).resolve()
        if file_path.exists() and source_dir in file_path.parents:
            file_path.unlink()

        self.uow.documents.delete(document)
        self.uow.commit()

    def _get_document(self, document_id: str) -> Document:
        document = self.uow.documents.get(document_id)
        if document is None:
            raise NotFoundError("Document not found")
        return document

    @staticmethod
    def _validate_pdf(file_name: str) -> None:
        if Path(file_name).suffix.lower() != ".pdf":
            raise BadRequestError("Only PDF files are supported")

    @staticmethod
    def _safe_file_name(file_name: str) -> str:
        return "".join(char if char.isalnum() or char in {".", "-", "_"} else "_" for char in file_name)

    @staticmethod
    def _sha256(file_path: Path) -> str:
        import hashlib

        hasher = hashlib.sha256()
        with file_path.open("rb") as handle:
            while chunk := handle.read(1024 * 1024):
                hasher.update(chunk)
        return hasher.hexdigest()

    @staticmethod
    def _build_preview_text(text: str, limit: int = 240) -> str:
        compact = " ".join(text.split())
        if len(compact) <= limit:
            return compact
        return compact[: limit - 3].rstrip() + "..."

    @staticmethod
    def _snapshot_document(document: Document) -> DocumentIngestRollbackSnapshot:
        return DocumentIngestRollbackSnapshot(
            parse_status=document.parse_status,
            total_pages=document.total_pages,
            file_hash=document.file_hash,
            metadata_json=document.metadata_json,
        )

    def _document_vector_ids(self, document_id: str) -> list[str]:
        return [
            item
            for item in self.db.scalars(
                select(DocumentChunk.vector_store_id).where(
                    DocumentChunk.doc_id == document_id,
                    DocumentChunk.vector_store_id.is_not(None),
                )
            ).all()
            if item
        ]

    def _recover_document_after_ingest_failure(
        self,
        *,
        document: Document,
        previous_document: DocumentIngestRollbackSnapshot,
        cached_ingest_exists: bool,
        recovery_metadata: dict[str, object] | None,
        exc: Exception,
    ) -> None:
        if cached_ingest_exists:
            document.parse_status = previous_document.parse_status
            document.total_pages = previous_document.total_pages
            document.file_hash = previous_document.file_hash
            document.metadata_json = previous_document.metadata_json
        else:
            document.parse_status = "failed"
            document.total_pages = previous_document.total_pages
            document.file_hash = previous_document.file_hash
            document.metadata_json = json.dumps(recovery_metadata or {"error": str(exc)}, ensure_ascii=False)
        self.uow.commit()

    def _delete_vector_points(self, point_ids: list[str]) -> None:
        if not point_ids:
            return
        delete_points = getattr(self.vector_store, "delete_points", None)
        if callable(delete_points):
            delete_points(point_ids)

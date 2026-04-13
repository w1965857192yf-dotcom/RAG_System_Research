from __future__ import annotations

import json
import shutil
from pathlib import Path
from uuid import uuid4

from fastapi import HTTPException, UploadFile, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from backend.app.core.config import Settings, get_settings
from backend.app.db.models import ChatSession, Document, DocumentChunk, DocumentPage
from backend.app.domain.documents.chunker import chunk_page_text
from backend.app.domain.documents.parser import parse_pdf_document
from backend.app.domain.documents.preview import build_pdf_preview
from backend.app.integrations.embeddings import EmbeddingProvider
from backend.app.integrations.qdrant import QdrantGateway, QdrantGatewayError, VectorPoint
from backend.app.schemas.document import (
    DocumentDetailResponse,
    DocumentIngestRequest,
    DocumentIngestResponse,
    DocumentPreviewResponse,
    DocumentSummaryResponse,
    DocumentUpdateRequest,
)
from backend.app.serializers.presenters import build_document_detail, build_document_summary


class DocumentService:
    def __init__(self, db: Session, settings: Settings | None = None) -> None:
        self.db = db
        self.settings = settings or get_settings()
        self.embedding_provider = EmbeddingProvider(self.settings)
        self.vector_store = QdrantGateway(self.settings)

    def list_documents(self) -> list[DocumentSummaryResponse]:
        documents = self.db.scalars(
            select(Document).order_by(Document.updated_at.desc(), Document.created_at.desc())
        ).all()
        return [build_document_summary(item) for item in documents]

    def get_document_detail(self, document_id: str) -> DocumentDetailResponse:
        return build_document_detail(self._get_document(document_id))

    def get_preferred_document(self) -> Document | None:
        document = self.db.scalar(
            select(Document)
            .where(Document.parse_status == "ingested")
            .order_by(Document.updated_at.desc(), Document.created_at.desc())
        )
        if document is not None:
            return document
        return self.db.scalar(select(Document).order_by(Document.updated_at.desc(), Document.created_at.desc()))

    def upload_document(self, upload_file: UploadFile, display_name: str | None = None) -> DocumentSummaryResponse:
        if not upload_file.filename:
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Missing file name")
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
        self.db.add(document)
        self.db.flush()
        document.file_url = f"/api/documents/{document.id}/content"
        self.db.commit()
        self.db.refresh(document)
        return build_document_summary(document)

    def update_document(self, document_id: str, payload: DocumentUpdateRequest) -> DocumentSummaryResponse:
        document = self._get_document(document_id)
        if "display_name" in payload.model_fields_set and payload.display_name is not None:
            document.display_name = payload.display_name.strip() or document.display_name
        self.db.commit()
        self.db.refresh(document)
        return build_document_summary(document)

    def ingest_document(self, document_id: str, payload: DocumentIngestRequest) -> DocumentIngestResponse:
        document = self._get_document(document_id)
        source_path = Path(document.storage_path).expanduser().resolve(strict=False)
        if not source_path.exists():
            document.parse_status = "failed"
            self.db.commit()
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Source file not found")

        previous_status = document.parse_status
        document.parse_status = "processing"
        self.db.commit()

        pages, file_hash = parse_pdf_document(source_path)
        total_pages = len(pages)
        parsed_page_count = sum(1 for page in pages if page.text.strip())
        if total_pages == 0:
            document.parse_status = "failed"
            document.metadata_json = json.dumps(
                {"error": "No extractable text found. Scanned or image-only PDF is not supported."},
                ensure_ascii=False,
            )
            self.db.commit()
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="No extractable text found. Scanned or image-only PDF is not supported.",
            )

        has_existing_chunks = self.db.scalar(
            select(DocumentChunk.id).where(DocumentChunk.doc_id == document.id).limit(1)
        )
        has_existing_pages = self.db.scalar(
            select(DocumentPage.id).where(DocumentPage.doc_id == document.id).limit(1)
        )
        if (has_existing_chunks or has_existing_pages) and not payload.force_reingest:
            document.parse_status = previous_status
            self.db.commit()
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Document has already been ingested. Use force_reingest to rebuild cached pages and chunks.",
            )

        if payload.force_reingest:
            self.db.query(DocumentChunk).filter(DocumentChunk.doc_id == document.id).delete()
            self.db.query(DocumentPage).filter(DocumentPage.doc_id == document.id).delete()
            self.vector_store.delete_document(document.id)
            self.db.commit()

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

        chunk_rows: list[DocumentChunk] = []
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

        vector_store_name = "sqlite_fallback"
        if self.vector_store.available and vector_points:
            try:
                if self.vector_store.upsert(vector_points):
                    vector_store_name = "qdrant"
            except QdrantGatewayError as exc:
                document.parse_status = "failed"
                document.metadata_json = json.dumps(
                    {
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
                    },
                    ensure_ascii=False,
                )
                self.db.commit()
                raise HTTPException(
                    status_code=status.HTTP_502_BAD_GATEWAY,
                    detail=f"Qdrant upsert failed: {exc}",
                ) from exc

        self.db.add_all(page_rows)
        self.db.add_all(chunk_rows)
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
        try:
            self.db.commit()
        except Exception:
            self.db.rollback()
            if vector_store_name == "qdrant":
                self.vector_store.delete_document(document.id)
            raise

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

    def get_preview(self, document_id: str, page_number: int) -> DocumentPreviewResponse:
        document = self._get_document(document_id)
        return build_pdf_preview(self.db, document, page_number)

    def delete_document(self, document_id: str) -> None:
        document = self._get_document(document_id)
        self.vector_store.delete_document(document.id)
        self.db.query(DocumentChunk).filter(DocumentChunk.doc_id == document.id).delete()
        self.db.query(DocumentPage).filter(DocumentPage.doc_id == document.id).delete()

        sessions = self.db.scalars(select(ChatSession).where(ChatSession.active_document_id == document.id)).all()
        for session in sessions:
            session.active_document_id = None

        manifest_path = Path(self.settings.manifest_dir).resolve() / f"{document.id}.json"
        if manifest_path.exists():
            manifest_path.unlink()

        file_path = Path(document.storage_path).expanduser().resolve(strict=False)
        source_dir = Path(self.settings.source_docs_dir).resolve()
        if file_path.exists() and source_dir in file_path.parents:
            file_path.unlink()

        self.db.delete(document)
        self.db.commit()

    def _get_document(self, document_id: str) -> Document:
        document = self.db.get(Document, document_id)
        if document is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
        return document

    @staticmethod
    def _validate_pdf(file_name: str) -> None:
        if Path(file_name).suffix.lower() != ".pdf":
            raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Only PDF files are supported")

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

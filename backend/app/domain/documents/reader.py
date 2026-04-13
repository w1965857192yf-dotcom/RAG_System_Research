from __future__ import annotations

from pathlib import Path

from fastapi import HTTPException, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from backend.app.db.models import Document


class DocumentReader:
    def __init__(self, db: Session) -> None:
        self.db = db

    def build_file_response(self, document_id: str) -> FileResponse:
        document = self._get_document(document_id)
        path = Path(document.storage_path).expanduser().resolve(strict=False)
        if not path.exists():
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document file not found")
        return FileResponse(path=path, filename=document.file_name, media_type="application/pdf")

    def _get_document(self, document_id: str) -> Document:
        document = self.db.get(Document, document_id)
        if document is None:
            raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Document not found")
        return document

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from backend.app.api.deps import get_db
from backend.app.domain.documents.reader import DocumentReader
from backend.app.domain.documents.service import DocumentService
from backend.app.schemas.document import (
    DocumentDetailResponse,
    DocumentIngestRequest,
    DocumentIngestResponse,
    DocumentPreviewResponse,
    DocumentSummaryResponse,
    DocumentUpdateRequest,
)

router = APIRouter()


@router.get("", response_model=list[DocumentSummaryResponse])
def list_documents(db: Session = Depends(get_db)) -> list[DocumentSummaryResponse]:
    return DocumentService(db).list_documents()


@router.post("/upload", response_model=DocumentSummaryResponse, status_code=status.HTTP_201_CREATED)
def upload_document(
    file: UploadFile = File(...),
    display_name: str | None = Form(default=None),
    db: Session = Depends(get_db),
) -> DocumentSummaryResponse:
    return DocumentService(db).upload_document(file, display_name)


@router.get("/{document_id}", response_model=DocumentDetailResponse)
def get_document(document_id: str, db: Session = Depends(get_db)) -> DocumentDetailResponse:
    return DocumentService(db).get_document_detail(document_id)


@router.patch("/{document_id}", response_model=DocumentSummaryResponse)
def update_document(
    document_id: str,
    payload: DocumentUpdateRequest,
    db: Session = Depends(get_db),
) -> DocumentSummaryResponse:
    return DocumentService(db).update_document(document_id, payload)


@router.post("/{document_id}/ingest", response_model=DocumentIngestResponse)
def ingest_document(
    document_id: str,
    payload: DocumentIngestRequest,
    db: Session = Depends(get_db),
) -> DocumentIngestResponse:
    return DocumentService(db).ingest_document(document_id, payload)


@router.get("/{document_id}/preview", response_model=DocumentPreviewResponse)
def get_document_preview(
    document_id: str,
    page_number: int = Query(..., ge=1),
    db: Session = Depends(get_db),
) -> DocumentPreviewResponse:
    return DocumentService(db).get_preview(document_id, page_number)


@router.get("/{document_id}/content", response_class=FileResponse)
def get_document_content(document_id: str, db: Session = Depends(get_db)) -> FileResponse:
    return DocumentReader(db).build_file_response(document_id)


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(document_id: str, db: Session = Depends(get_db)) -> Response:
    DocumentService(db).delete_document(document_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)

from fastapi import APIRouter, Depends, File, Form, Query, Response, UploadFile, status
from fastapi.responses import FileResponse

from backend.app.api.deps import (
    get_document_content_query,
    get_document_preview_query,
    get_document_service,
)
from backend.app.application.documents.queries import DocumentContentQuery, DocumentPreviewQuery
from backend.app.application.documents.service import DocumentService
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
def list_documents(service: DocumentService = Depends(get_document_service)) -> list[DocumentSummaryResponse]:
    return service.list_documents()


@router.post("/upload", response_model=DocumentSummaryResponse, status_code=status.HTTP_201_CREATED)
def upload_document(
    file: UploadFile = File(...),
    display_name: str | None = Form(default=None),
    service: DocumentService = Depends(get_document_service),
) -> DocumentSummaryResponse:
    return service.upload_document(file, display_name)


@router.get("/{document_id}", response_model=DocumentDetailResponse)
def get_document(
    document_id: str,
    service: DocumentService = Depends(get_document_service),
) -> DocumentDetailResponse:
    return service.get_document_detail(document_id)


@router.patch("/{document_id}", response_model=DocumentSummaryResponse)
def update_document(
    document_id: str,
    payload: DocumentUpdateRequest,
    service: DocumentService = Depends(get_document_service),
) -> DocumentSummaryResponse:
    return service.update_document(document_id, payload)


@router.post("/{document_id}/ingest", response_model=DocumentIngestResponse)
def ingest_document(
    document_id: str,
    payload: DocumentIngestRequest,
    service: DocumentService = Depends(get_document_service),
) -> DocumentIngestResponse:
    return service.ingest_document(document_id, payload)


@router.get("/{document_id}/preview", response_model=DocumentPreviewResponse)
def get_document_preview(
    document_id: str,
    page_number: int = Query(..., ge=1),
    preview_query: DocumentPreviewQuery = Depends(get_document_preview_query),
) -> DocumentPreviewResponse:
    return preview_query.get_preview(document_id, page_number)


@router.get("/{document_id}/content", response_class=FileResponse)
def get_document_content(
    document_id: str,
    content_query: DocumentContentQuery = Depends(get_document_content_query),
) -> FileResponse:
    document_file = content_query.get_file(document_id)
    return FileResponse(
        path=document_file.path,
        filename=document_file.file_name,
        media_type=document_file.media_type,
    )


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_document(
    document_id: str,
    service: DocumentService = Depends(get_document_service),
) -> Response:
    service.delete_document(document_id)
    return Response(status_code=status.HTTP_204_NO_CONTENT)

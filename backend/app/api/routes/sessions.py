from fastapi import APIRouter, Depends, HTTPException, Query, Response, status

from backend.app.api.deps import get_session_service
from backend.app.application.sessions.service import SessionService
from backend.app.schemas.session import (
    SessionCreateRequest,
    SessionDetailResponse,
    SessionSummaryResponse,
    SessionUpdateRequest,
)

router = APIRouter()


@router.get("", response_model=list[SessionSummaryResponse])
def list_sessions(
    search: str | None = Query(default=None),
    service: SessionService = Depends(get_session_service),
) -> list[SessionSummaryResponse]:
    return service.list_sessions(search)


@router.post("", response_model=SessionSummaryResponse, status_code=status.HTTP_201_CREATED)
def create_session(
    payload: SessionCreateRequest,
    service: SessionService = Depends(get_session_service),
) -> SessionSummaryResponse:
    return service.create_session(payload)


@router.get("/{session_id}", response_model=SessionDetailResponse)
def get_session(
    session_id: str,
    service: SessionService = Depends(get_session_service),
) -> SessionDetailResponse:
    session_detail = service.get_session_detail(session_id)
    if session_detail is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    return session_detail


@router.patch("/{session_id}", response_model=SessionDetailResponse)
def update_session(
    session_id: str,
    payload: SessionUpdateRequest,
    service: SessionService = Depends(get_session_service),
) -> SessionDetailResponse:
    session_detail = service.update_session(session_id, payload)
    if session_detail is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    return session_detail


@router.delete("/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_session(
    session_id: str,
    service: SessionService = Depends(get_session_service),
) -> Response:
    deleted = service.delete_session(session_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("")
def clear_sessions(service: SessionService = Depends(get_session_service)) -> dict[str, int]:
    deleted_count = service.clear_sessions()
    return {"deleted_count": deleted_count}

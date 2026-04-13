from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy.orm import Session

from backend.app.api.deps import get_db
from backend.app.domain.sessions.service import SessionService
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
    db: Session = Depends(get_db),
) -> list[SessionSummaryResponse]:
    return SessionService(db).list_sessions(search)


@router.post("", response_model=SessionSummaryResponse, status_code=status.HTTP_201_CREATED)
def create_session(
    payload: SessionCreateRequest,
    db: Session = Depends(get_db),
) -> SessionSummaryResponse:
    return SessionService(db).create_session(payload)


@router.get("/{session_id}", response_model=SessionDetailResponse)
def get_session(session_id: str, db: Session = Depends(get_db)) -> SessionDetailResponse:
    session_detail = SessionService(db).get_session_detail(session_id)
    if session_detail is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    return session_detail


@router.patch("/{session_id}", response_model=SessionDetailResponse)
def update_session(
    session_id: str,
    payload: SessionUpdateRequest,
    db: Session = Depends(get_db),
) -> SessionDetailResponse:
    session_detail = SessionService(db).update_session(session_id, payload)
    if session_detail is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    return session_detail


@router.delete("/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete_session(session_id: str, db: Session = Depends(get_db)) -> Response:
    deleted = SessionService(db).delete_session(session_id)
    if not deleted:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Session not found")
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.delete("")
def clear_sessions(db: Session = Depends(get_db)) -> dict[str, int]:
    deleted_count = SessionService(db).clear_sessions()
    return {"deleted_count": deleted_count}

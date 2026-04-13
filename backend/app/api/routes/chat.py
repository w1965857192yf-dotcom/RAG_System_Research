from fastapi import APIRouter, BackgroundTasks, Depends
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from backend.app.api.deps import get_db
from backend.app.domain.chat.service import ChatService
from backend.app.schemas.chat import ChatQueryRequest

router = APIRouter()


@router.post("/stream")
def stream_chat(
    payload: ChatQueryRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
) -> StreamingResponse:
    stream = ChatService(db).build_stream(payload, background_tasks=background_tasks)
    return StreamingResponse(
        stream,
        media_type="text/event-stream",
        background=background_tasks,
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )

from fastapi import APIRouter, BackgroundTasks, Depends
from fastapi.responses import StreamingResponse

from backend.app.api.chat_stream import iter_sse_events
from backend.app.api.deps import get_stream_chat_use_case
from backend.app.application.chat.stream_chat import StreamChatUseCase
from backend.app.schemas.chat import ChatQueryRequest

router = APIRouter()


@router.post("/stream")
def stream_chat(
    payload: ChatQueryRequest,
    background_tasks: BackgroundTasks,
    use_case: StreamChatUseCase = Depends(get_stream_chat_use_case),
) -> StreamingResponse:
    stream = use_case.build_stream(
        session_id=payload.session_id,
        question=payload.question,
        document_id=payload.document_id,
    )
    return StreamingResponse(
        iter_sse_events(stream),
        media_type="text/event-stream",
        background=background_tasks,
        headers={
            "Cache-Control": "no-cache",
            "Connection": "keep-alive",
            "X-Accel-Buffering": "no",
        },
    )

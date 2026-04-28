from __future__ import annotations

import json
from collections.abc import Iterator

from backend.app.application.chat.stream_types import ChatStreamEvent


def iter_sse_events(events: Iterator[ChatStreamEvent]) -> Iterator[str]:
    for event in events:
        payload = json.dumps(event.payload, ensure_ascii=False)
        yield f"event: {event.event}\ndata: {payload}\n\n"

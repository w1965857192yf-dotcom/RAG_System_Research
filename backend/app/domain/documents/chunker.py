from __future__ import annotations

from dataclasses import dataclass


@dataclass(slots=True)
class ChunkDraft:
    chunk_index: int
    page_number: int
    text: str
    start_char: int
    end_char: int


def chunk_page_text(page_number: int, text: str, chunk_size: int, chunk_overlap: int) -> list[ChunkDraft]:
    if not text or not text.strip():
        return []
    spans = _split_text(text, chunk_size, chunk_overlap)
    return [
        ChunkDraft(
            chunk_index=index,
            page_number=page_number,
            text=text[segment_start:segment_end],
            start_char=segment_start,
            end_char=segment_end,
        )
        for index, (segment_start, segment_end) in enumerate(spans, start=1)
    ]


def _split_text(text: str, chunk_size: int, chunk_overlap: int) -> list[tuple[int, int]]:
    content_start = _trim_left(text, 0, len(text))
    content_end = _trim_right(text, content_start, len(text))
    if content_start >= content_end:
        return []

    spans: list[tuple[int, int]] = []
    cursor = content_start
    safe_chunk_size = max(chunk_size, 1)
    safe_overlap = max(chunk_overlap, 0)

    while cursor < content_end:
        max_end = min(cursor + safe_chunk_size, content_end)
        end = _choose_chunk_end(text, cursor, max_end, content_end)
        segment_start = _trim_left(text, cursor, end)
        segment_end = _trim_right(text, segment_start, end)
        if segment_start >= segment_end:
            break
        spans.append((segment_start, segment_end))
        if segment_end >= content_end:
            break
        rewind_start = max(segment_end - safe_overlap, segment_start + 1)
        next_cursor = _trim_left(text, rewind_start, content_end)
        if next_cursor <= segment_start:
            next_cursor = _trim_left(text, segment_end, content_end)
        if next_cursor <= segment_start:
            next_cursor = segment_end
        cursor = next_cursor

    return spans


def _choose_chunk_end(text: str, start: int, max_end: int, limit: int) -> int:
    if max_end >= limit:
        return limit

    floor = min(limit, start + max(1, int((max_end - start) * 0.6)))
    for boundary_pattern in ("\n\n", "\n", "。", "！", "？", ".", "!", "?", ";", "；", "，", ",", " "):
        index = text.rfind(boundary_pattern, floor, max_end)
        if index >= start:
            candidate = index + len(boundary_pattern)
            trimmed = _trim_right(text, start, candidate)
            if trimmed > start:
                return trimmed
    return max_end


def _trim_left(text: str, start: int, end: int) -> int:
    while start < end and text[start].isspace():
        start += 1
    return start


def _trim_right(text: str, start: int, end: int) -> int:
    while end > start and text[end - 1].isspace():
        end -= 1
    return end

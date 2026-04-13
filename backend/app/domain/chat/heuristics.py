from __future__ import annotations

import re

_DIRECT_ENGLISH_MESSAGES = {
    "hi",
    "hello",
    "hey",
    "thanks",
    "thank you",
    "ok",
    "okay",
}

_DIRECT_CHINESE_TOKENS = (
    "你好",
    "您好",
    "嗨",
    "哈喽",
    "谢谢",
    "多谢",
    "感谢",
    "再见",
    "拜拜",
)


def normalize_message(text: str) -> str:
    return re.sub(r"\s+", " ", text.strip().lower())


def is_small_talk_message(text: str) -> bool:
    normalized = normalize_message(text)
    if not normalized:
        return False
    if normalized in _DIRECT_ENGLISH_MESSAGES:
        return True

    compact = re.sub(r"[\s,.!?;:，。！？；：~～]+", "", text.strip())
    if not compact or len(compact) > 12:
        return False
    return any(token in compact for token in _DIRECT_CHINESE_TOKENS)

from __future__ import annotations

from collections.abc import Iterator
from typing import Any

from backend.app.core.config import Settings

try:  # pragma: no cover - optional dependency
    from langchain_core.prompts import ChatPromptTemplate
    from langchain_openai import ChatOpenAI
except Exception:  # pragma: no cover
    ChatPromptTemplate = None  # type: ignore[assignment]
    ChatOpenAI = None  # type: ignore[assignment]


class ChatModelProvider:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._client = None
        if settings.openai_api_key and ChatOpenAI is not None:
            self._client = ChatOpenAI(
                model=settings.chat_model,
                api_key=settings.openai_api_key,
                base_url=settings.openai_base_url,
                temperature=0.2,
            )

    @property
    def enabled(self) -> bool:
        return self._client is not None and ChatPromptTemplate is not None

    def complete(self, system_prompt: str, human_prompt: str, variables: dict[str, Any]) -> str | None:
        chain = self._build_chain(system_prompt, human_prompt)
        if chain is None:
            return None
        try:
            response = chain.invoke(variables)
        except Exception:
            return None
        return self._message_to_text(response).strip() or None

    def stream(self, system_prompt: str, human_prompt: str, variables: dict[str, Any]) -> Iterator[str]:
        chain = self._build_chain(system_prompt, human_prompt)
        if chain is None:
            return iter(())

        def iterator() -> Iterator[str]:
            emitted = False
            try:
                for chunk in chain.stream(variables):
                    text = self._message_to_text(chunk)
                    if text:
                        emitted = True
                        yield text
                return
            except Exception:
                if emitted:
                    return

            try:
                response = chain.invoke(variables)
            except Exception:
                return

            text = self._message_to_text(response).strip()
            if text:
                yield text

        return iterator()

    def _build_chain(self, system_prompt: str, human_prompt: str):
        if not self.enabled:
            return None
        prompt = ChatPromptTemplate.from_messages([("system", system_prompt), ("human", human_prompt)])
        return prompt | self._client

    @staticmethod
    def _message_to_text(message: Any) -> str:
        content = getattr(message, "content", message)
        if isinstance(content, str):
            return content
        if isinstance(content, list):
            pieces: list[str] = []
            for item in content:
                if isinstance(item, dict):
                    text = item.get("text")
                    if text:
                        pieces.append(str(text))
                else:
                    pieces.append(str(item))
            return "".join(pieces)
        return str(content)

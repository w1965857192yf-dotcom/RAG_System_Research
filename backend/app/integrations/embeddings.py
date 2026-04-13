from __future__ import annotations

import hashlib
import math
from collections.abc import Iterable

from backend.app.core.config import Settings

try:  # pragma: no cover - optional dependency
    from llama_index.embeddings.openai import OpenAIEmbedding
except Exception:  # pragma: no cover
    OpenAIEmbedding = None  # type: ignore[assignment]

try:  # pragma: no cover - optional dependency
    from sentence_transformers import SentenceTransformer
except Exception:  # pragma: no cover
    SentenceTransformer = None  # type: ignore[assignment]


class EmbeddingProvider:
    def __init__(self, settings: Settings) -> None:
        self.settings = settings
        self._local = None
        self._openai = None

        if settings.local_embedding_model and SentenceTransformer is not None:
            try:
                self._local = SentenceTransformer(settings.local_embedding_model, local_files_only=True)
            except Exception:
                self._local = None

        if self._local is None and settings.openai_api_key and OpenAIEmbedding is not None:
            self._openai = OpenAIEmbedding(
                model=settings.embedding_model,
                api_key=settings.openai_api_key,
                api_base=settings.openai_base_url,
            )

    @property
    def backend_name(self) -> str:
        if self._local is not None:
            return f"local:{self.settings.local_embedding_model}"
        if self._openai is not None:
            return f"openai:{self.settings.embedding_model}"
        return "deterministic"

    def embed_text(self, text: str) -> list[float]:
        return self.embed_texts([text])[0]

    def embed_texts(self, texts: Iterable[str]) -> list[list[float]]:
        items = list(texts)
        if not items:
            return []
        if self._local is not None:
            vectors = self._local.encode(items, normalize_embeddings=True)
            return [[float(value) for value in vector] for vector in vectors]
        if self._openai is not None:
            return [list(vector) for vector in self._openai.get_text_embedding_batch(items)]
        return [self._deterministic_embedding(text) for text in items]

    @staticmethod
    def cosine_similarity(left: list[float], right: list[float]) -> float:
        if not left or not right or len(left) != len(right):
            return 0.0
        numerator = sum(a * b for a, b in zip(left, right, strict=True))
        left_norm = math.sqrt(sum(value * value for value in left))
        right_norm = math.sqrt(sum(value * value for value in right))
        if left_norm == 0 or right_norm == 0:
            return 0.0
        return numerator / (left_norm * right_norm)

    @staticmethod
    def _deterministic_embedding(text: str, *, dimensions: int = 128) -> list[float]:
        vector = [0.0] * dimensions
        tokens = [token for token in "".join(char if char.isalnum() else " " for char in text.lower()).split() if token]
        if not tokens:
            return vector
        for token in tokens:
            digest = hashlib.sha256(token.encode("utf-8")).digest()
            for offset in range(0, min(len(digest), dimensions), 2):
                index = (digest[offset] + offset) % dimensions
                direction = 1.0 if digest[offset + 1] % 2 == 0 else -1.0
                vector[index] += direction
        norm = math.sqrt(sum(value * value for value in vector))
        if norm == 0:
            return vector
        return [value / norm for value in vector]

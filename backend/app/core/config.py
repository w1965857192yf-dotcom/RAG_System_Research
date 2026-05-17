from functools import lru_cache

from pydantic import AliasChoices, Field
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    app_name: str = "Traceable RAG System"
    app_env: str = "development"
    api_prefix: str = "/api"
    database_url: str = "sqlite:///./backend/data/app.db"
    cors_origins: str = "http://localhost:5173"

    # 模型
    openai_api_key: str | None = None
    openai_base_url: str| None = None
    chat_model: str = Field(
        default="gpt-5.4-nano",
        validation_alias=AliasChoices("CHAT_MODEL", "OPENAI_CHAT_MODEL"),
    )
    embedding_model: str = Field(
        default="text-embedding-3-small",
        validation_alias=AliasChoices("EMBEDDING_MODEL", "OPENAI_EMBEDDING_MODEL"),
    )
    local_embedding_model: str = "BAAI/bge-small-zh-v1.5"

    # 向量数据库
    qdrant_url: str | None = None
    qdrant_api_key: str | None = None
    qdrant_collection_name: str = "traceable_rag_chunks"
    qdrant_timeout_seconds: int = 30

    top_k: int = 3
    reference_limit: int = 3
    retrieval_min_score: float | None = 0.35
    chunk_size: int = 600
    chunk_overlap: int = 100
    source_docs_dir: str = "backend/data/source_docs"
    manifest_dir: str = "backend/data/manifests"

    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",
    )

    def get_cors_origins(self) -> list[str]:
        return [item.strip() for item in self.cors_origins.split(",") if item.strip()]


@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()

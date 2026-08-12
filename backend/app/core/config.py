"""Typed application configuration, sourced entirely from the environment."""
from functools import lru_cache
from pathlib import Path
from typing import Annotated
from urllib.parse import quote

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

# app/core/config.py -> app/core -> app -> backend -> repository root
_REPO_ROOT = Path(__file__).resolve().parents[3]


class Settings(BaseSettings):
    """All runtime configuration. No secret has a usable default."""

    model_config = SettingsConfigDict(
        env_file=_REPO_ROOT / ".env",
        env_file_encoding="utf-8",
        extra="ignore",
        case_sensitive=False,
    )

    mysql_host: str = "localhost"
    mysql_port: int = 3306
    mysql_database: str = "resume_rag"
    mysql_test_database: str = "resume_rag_test"
    mysql_user: str = "rag_app"
    mysql_password: str = ""

    jwt_secret: str
    jwt_algorithm: str = "HS256"
    jwt_expire_minutes: int = 60 * 24

    groq_api_key: str
    groq_model: str = "llama-3.3-70b-versatile"
    groq_timeout_seconds: int = 60

    embedding_model: str = "sentence-transformers/all-MiniLM-L6-v2"
    chroma_persist_directory: str = "../chroma_data"
    chroma_collection: str = "document_chunks"

    upload_directory: str = "../uploads"
    max_upload_mb: int = 10

    chunk_size: int = 800
    chunk_overlap: int = 150

    retrieval_top_k: int = 6
    # Tuned for all-MiniLM-L6-v2, whose cosine similarities for genuinely
    # related resume/JD passages commonly land in the 0.2-0.4 band. A 0.25
    # floor was observed rejecting real matches — a question about missing
    # requirements retrieved a single chunk at 0.27 and dropped the rest.
    similarity_threshold: float = 0.15
    mmr_lambda: float = 0.6
    per_type_quota: int = 3

    cors_origins: Annotated[list[str], NoDecode] = Field(
        default_factory=lambda: ["http://localhost:5173"]
    )
    log_level: str = "INFO"

    @field_validator("cors_origins", mode="before")
    @classmethod
    def _split_origins(cls, value: object) -> object:
        """Allow CORS_ORIGINS to be given as a comma-separated string."""
        if isinstance(value, str):
            return [origin.strip() for origin in value.split(",") if origin.strip()]
        return value

    def _url_for(self, database: str) -> str:
        """Build a SQLAlchemy DSN, percent-encoding the credentials.

        A password containing @ : / % or # would otherwise corrupt the
        user/host boundary of the URL and break the connection.

        `quote`, not `quote_plus`: quote_plus encodes a space as "+", but
        SQLAlchemy's URL parser decodes with unquote, which leaves "+"
        untouched. A password containing a space would silently arrive at
        MySQL corrupted. Verified against sqlalchemy 2.0.36.
        """
        user = quote(self.mysql_user, safe="")
        password = quote(self.mysql_password, safe="")
        return (
            f"mysql+pymysql://{user}:{password}"
            f"@{self.mysql_host}:{self.mysql_port}/{database}?charset=utf8mb4"
        )

    @property
    def database_url(self) -> str:
        """SQLAlchemy URL for the application database."""
        return self._url_for(self.mysql_database)

    @property
    def test_database_url(self) -> str:
        """SQLAlchemy URL for the isolated test database."""
        return self._url_for(self.mysql_test_database)


@lru_cache
def get_settings() -> Settings:
    """Return the process-wide settings singleton."""
    return Settings()

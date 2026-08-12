"""One exception hierarchy, mapped to one client-facing JSON envelope."""
from typing import Any, Optional


class AppError(Exception):
    """Base for every deliberate application failure."""

    status_code: int = 500
    code: str = "app_error"

    def __init__(self, message: str, details: Optional[dict[str, Any]] = None) -> None:
        super().__init__(message)
        self.message = message
        self.details: dict[str, Any] = details or {}

    def to_dict(self) -> dict[str, Any]:
        """Render the envelope body."""
        return {"code": self.code, "message": self.message, "details": self.details}


class ValidationError(AppError):
    """Client sent something structurally acceptable but semantically wrong."""

    status_code = 400
    code = "validation_error"


class AuthError(AppError):
    """Missing, invalid, or expired credentials."""

    status_code = 401
    code = "auth_error"


class NotFoundError(AppError):
    """Requested resource does not exist for this user."""

    status_code = 404
    code = "not_found"


class DocumentParseError(AppError):
    """File could not be read: unsupported, empty, or corrupt."""

    status_code = 422
    code = "document_parse_error"


class EmbeddingError(AppError):
    """The embedding model failed to load or encode."""

    status_code = 503
    code = "embedding_error"


class VectorStoreError(AppError):
    """ChromaDB was unreachable or rejected the operation."""

    status_code = 503
    code = "vector_store_error"


class LLMError(AppError):
    """Groq failed. Never degrade this into an invented answer."""

    status_code = 503
    code = "llm_error"


class NoRelevantContextError(AppError):
    """Retrieval found nothing above the similarity floor.

    Status 200 on purpose: "I could not find evidence in your documents" is
    a correct, successful answer, not an HTTP failure. It exists so the RAG
    chain has one exit path; the chat service converts it into a normal
    response body rather than letting it reach a client as an error.
    """

    status_code = 200
    code = "no_relevant_context"

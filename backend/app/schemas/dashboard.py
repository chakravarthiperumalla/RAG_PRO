"""Dashboard aggregate contract."""
from pydantic import BaseModel

from app.schemas.chat import ChatSessionSummary
from app.schemas.document import DocumentResponse


class DashboardResponse(BaseModel):
    """Counts and recent activity for the signed-in user."""

    total_documents: int
    resumes: int
    job_descriptions: int
    total_chunks: int
    chat_sessions: int
    documents_by_type: dict[str, int]
    recent_documents: list[DocumentResponse]
    recent_sessions: list[ChatSessionSummary]

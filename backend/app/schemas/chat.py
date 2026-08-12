"""Chat request and response contracts, including the citation payload."""
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict, Field

from app.models import DocumentType


class ChatRequest(BaseModel):
    """One question, optionally scoped to a session and document set."""

    question: str = Field(min_length=1, max_length=2000)
    session_id: Optional[int] = None
    document_types: Optional[list[DocumentType]] = None
    document_ids: Optional[list[int]] = None


class SourceResponse(BaseModel):
    """One citation. `index` matches the [n] markers inside the answer."""

    index: int
    document_id: int
    filename: str
    page: Optional[int] = None
    section: Optional[str] = None
    chunk_id: str
    similarity: float
    content: str


class ChatResponse(BaseModel):
    """A generated answer with its evidence and session context."""

    session_id: int
    message_id: int
    answer: str
    sources: list[SourceResponse]
    grounded: bool
    latency_ms: int


class ChatMessageResponse(BaseModel):
    """One stored turn in a conversation."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    role: str
    content: str
    sources: Optional[list[SourceResponse]] = None
    created_at: datetime


class ChatSessionResponse(BaseModel):
    """A conversation with its full message history."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    created_at: datetime
    messages: list[ChatMessageResponse] = []


class ChatSessionSummary(BaseModel):
    """A conversation without its messages, for the sidebar list."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    title: str
    created_at: datetime


class ChatSessionListResponse(BaseModel):
    """All of a user's conversations, newest first."""

    total: int
    items: list[ChatSessionSummary]

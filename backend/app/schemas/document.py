"""Document request and response contracts."""
from datetime import datetime
from typing import Optional

from pydantic import BaseModel, ConfigDict

from app.models import DocumentType, ProcessingStatus


class DocumentResponse(BaseModel):
    """Summary view used in lists and immediately after upload."""

    model_config = ConfigDict(from_attributes=True)

    id: int
    filename: str
    document_type: DocumentType
    file_type: str
    size_bytes: int
    processing_status: ProcessingStatus
    chunk_count: int
    error_message: Optional[str] = None
    upload_date: datetime


class ChunkPreview(BaseModel):
    """One chunk, as shown in the document detail view and citation panel."""

    model_config = ConfigDict(from_attributes=True)

    chunk_id: str
    chunk_index: int
    section: Optional[str]
    page: Optional[int]
    content: str


class DocumentDetailResponse(DocumentResponse):
    """Full view including the chunks produced for this document."""

    chunks: list[ChunkPreview] = []


class DocumentListResponse(BaseModel):
    """A page of documents plus the total count."""

    total: int
    items: list[DocumentResponse]

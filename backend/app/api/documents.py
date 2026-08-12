"""Document routes. Thin: validate, delegate, return."""
from typing import Annotated, Optional

from fastapi import APIRouter, File, Form, Query, UploadFile, status

from app.deps import CurrentUser, DbSession, Store
from app.models import DocumentType
from app.schemas.document import (
    ChunkPreview, DocumentDetailResponse, DocumentListResponse, DocumentResponse,
)
from app.services.document_service import DocumentService

router = APIRouter(prefix="/api/documents", tags=["documents"])


@router.post("/upload", response_model=DocumentResponse, status_code=status.HTTP_201_CREATED)
async def upload_document(
    current_user: CurrentUser,
    db: DbSession,
    store: Store,
    file: Annotated[UploadFile, File(description="PDF, DOCX, TXT, or Markdown")],
    document_type: Annotated[DocumentType, Form()],
) -> DocumentResponse:
    """Upload a document and ingest it into the vector store."""
    content = await file.read()
    service = DocumentService(db, store)
    document = service.create_from_upload(
        user=current_user,
        filename=file.filename or "upload",
        content=content,
        document_type=document_type,
    )
    return DocumentResponse.model_validate(document)


@router.get("", response_model=DocumentListResponse)
async def list_documents(
    current_user: CurrentUser,
    db: DbSession,
    store: Store,
    document_type: Annotated[Optional[DocumentType], Query()] = None,
    search: Annotated[Optional[str], Query(max_length=255)] = None,
) -> DocumentListResponse:
    """List the authenticated user's documents."""
    documents = DocumentService(db, store).list_for_user(
        current_user.id, document_type=document_type, search=search
    )
    return DocumentListResponse(
        total=len(documents),
        items=[DocumentResponse.model_validate(document) for document in documents],
    )


@router.get("/{document_id}", response_model=DocumentDetailResponse)
async def get_document(
    document_id: int, current_user: CurrentUser, db: DbSession, store: Store
) -> DocumentDetailResponse:
    """Return one document with its chunks."""
    service = DocumentService(db, store)
    document = service.get_for_user(document_id, current_user.id)
    chunks = service.get_chunks(document_id, current_user.id)

    detail = DocumentDetailResponse.model_validate(document)
    detail.chunks = [ChunkPreview.model_validate(chunk) for chunk in chunks]
    return detail


@router.delete("/{document_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_document(
    document_id: int, current_user: CurrentUser, db: DbSession, store: Store
) -> None:
    """Delete a document and everything derived from it."""
    DocumentService(db, store).delete_for_user(document_id, current_user.id)

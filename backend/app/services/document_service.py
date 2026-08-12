"""Upload, ingest, list, and delete documents.

Ingestion runs synchronously inside the upload request. Slice A documents are
small enough that this completes in well under a second with a warm model, and
it keeps the status contract honest: when the response arrives, the document is
genuinely queryable.
"""
from __future__ import annotations

import logging
import uuid
from pathlib import Path
from typing import Optional

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AppError, DocumentParseError, NotFoundError, ValidationError
from app.models import Document, DocumentChunk, DocumentType, ProcessingStatus, User
from app.rag.chunker import chunk_pages
from app.rag.parsers import SUPPORTED_EXTENSIONS, parse_document
from app.rag.vector_store import VectorStore

logger = logging.getLogger(__name__)


class DocumentService:
    """Owns the document lifecycle from bytes on the wire to queryable chunks."""

    def __init__(self, db: Session, vector_store: VectorStore) -> None:
        self._db = db
        self._store = vector_store
        self._settings = get_settings()

    def _upload_dir(self) -> Path:
        directory = Path(self._settings.upload_directory)
        directory.mkdir(parents=True, exist_ok=True)
        return directory

    def create_from_upload(
        self, user: User, filename: str, content: bytes, document_type: DocumentType
    ) -> Document:
        """Validate, persist to disk, record, then ingest. Returns the document.

        Unsupported extensions and unreadable (empty) content are reported as
        DocumentParseError (422) — the same failure a corrupt or unparsable
        file produces later in the pipeline, so a client only needs one error
        code to mean "this file cannot be read". An oversized file is a
        request-shape problem, not a content problem, so it stays a
        ValidationError (400).
        """
        extension = Path(filename).suffix.lower().lstrip(".")
        if extension not in SUPPORTED_EXTENSIONS:
            raise DocumentParseError(
                f"Unsupported file type '.{extension}'. "
                f"Supported: {', '.join(sorted('.' + e for e in SUPPORTED_EXTENSIONS))}.",
                details={"filename": filename},
            )

        max_bytes = self._settings.max_upload_mb * 1024 * 1024
        if len(content) > max_bytes:
            raise ValidationError(
                f"File exceeds the maximum size of {self._settings.max_upload_mb} MB.",
                details={"size_bytes": len(content)},
            )
        if not content.strip():
            raise DocumentParseError(
                "The uploaded file is empty.", details={"filename": filename}
            )

        safe_name = Path(filename).name
        stored_path = self._upload_dir() / f"{user.id}_{uuid.uuid4().hex}_{safe_name}"
        stored_path.write_bytes(content)

        document = Document(
            user_id=user.id,
            filename=safe_name,
            stored_path=str(stored_path),
            document_type=document_type,
            file_type=extension,
            size_bytes=len(content),
            processing_status=ProcessingStatus.PENDING,
        )
        self._db.add(document)
        self._db.commit()
        self._db.refresh(document)
        logger.info("uploaded document id=%s user=%s type=%s",
                    document.id, user.id, document_type.value)

        return self.process(document.id, user.id)

    def process(self, document_id: int, user_id: int) -> Document:
        """Parse, chunk, embed, and index one document. Idempotent per document."""
        document = self.get_for_user(document_id, user_id)

        document.processing_status = ProcessingStatus.PROCESSING
        document.error_message = None
        self._db.commit()

        try:
            pages = parse_document(Path(document.stored_path), document.file_type)
            chunks = chunk_pages(pages, document.document_type)
            if not chunks:
                raise ValidationError(
                    "No chunks could be produced from this document.",
                    details={"filename": document.filename},
                )

            self._db.query(DocumentChunk).filter(
                DocumentChunk.document_id == document.id
            ).delete(synchronize_session=False)

            self._db.add_all(
                DocumentChunk(
                    document_id=document.id,
                    user_id=user_id,
                    chunk_id=f"{document.id}:{chunk.index}",
                    chunk_index=chunk.index,
                    content=chunk.content,
                    section=chunk.section,
                    page=chunk.page,
                )
                for chunk in chunks
            )

            self._store.add_chunks(
                user_id=user_id,
                document_id=document.id,
                filename=document.filename,
                document_type=document.document_type.value,
                chunks=chunks,
            )

            document.chunk_count = len(chunks)
            document.processing_status = ProcessingStatus.COMPLETED
            self._db.commit()
            logger.info("processed document id=%s into %d chunk(s)", document.id, len(chunks))

        except AppError as exc:
            self._db.rollback()
            self._discard_vectors(user_id, document_id)
            document = self.get_for_user(document_id, user_id)
            document.processing_status = ProcessingStatus.FAILED
            document.error_message = exc.message
            document.chunk_count = 0
            self._db.commit()
            logger.warning("processing failed for document %s: %s", document_id, exc.message)
            raise
        except Exception as exc:
            self._db.rollback()
            self._discard_vectors(user_id, document_id)
            document = self.get_for_user(document_id, user_id)
            document.processing_status = ProcessingStatus.FAILED
            document.error_message = "Processing failed unexpectedly."
            document.chunk_count = 0
            self._db.commit()
            logger.exception("unexpected processing failure for document %s", document_id)
            raise AppError("Document processing failed.") from exc

        self._db.refresh(document)
        return document

    def _discard_vectors(self, user_id: int, document_id: int) -> None:
        """Best-effort removal of vectors written before a failure.

        add_chunks may have already succeeded when the database commit fails.
        Without this the row reads FAILED with chunk_count 0 while the content
        is still searchable in Chroma, with no DocumentChunk rows to cite it —
        the two stores disagree and nothing surfaces the disagreement.
        """
        try:
            self._store.delete_document(user_id=user_id, document_id=document_id)
        except Exception:
            # Deliberately broad and non-re-raising: this is compensating
            # cleanup on a path that is already failing, so it must never
            # raise and mask the original error. Unlike VectorStore's own
            # _PROGRAMMING_ERRORS re-raise convention, a bug here should not
            # replace the real failure with a new one.
            logger.critical(
                "orphaned vectors for document %s: processing failed and cleanup "
                "also failed. The vector store and database now disagree.",
                document_id,
            )

    def list_for_user(
        self,
        user_id: int,
        document_type: Optional[DocumentType] = None,
        search: Optional[str] = None,
    ) -> list[Document]:
        """Return this user's documents, newest first, optionally filtered."""
        statement = select(Document).where(Document.user_id == user_id)
        if document_type is not None:
            statement = statement.where(Document.document_type == document_type)
        if search:
            statement = statement.where(Document.filename.ilike(f"%{search}%"))
        statement = statement.order_by(Document.upload_date.desc(), Document.id.desc())
        return list(self._db.execute(statement).scalars().all())

    def get_for_user(self, document_id: int, user_id: int) -> Document:
        """Fetch one document, scoped to its owner.

        A document belonging to someone else raises NotFoundError rather than a
        403, so the endpoint does not reveal that the id exists.
        """
        document = self._db.execute(
            select(Document).where(Document.id == document_id, Document.user_id == user_id)
        ).scalar_one_or_none()
        if document is None:
            raise NotFoundError("Document not found.", details={"document_id": document_id})
        return document

    def get_chunks(self, document_id: int, user_id: int) -> list[DocumentChunk]:
        """Return the chunks of one owned document, in order."""
        self.get_for_user(document_id, user_id)
        return list(
            self._db.execute(
                select(DocumentChunk)
                .where(DocumentChunk.document_id == document_id,
                       DocumentChunk.user_id == user_id)
                .order_by(DocumentChunk.chunk_index)
            ).scalars().all()
        )

    def delete_for_user(self, document_id: int, user_id: int) -> None:
        """Delete a document, its chunks, its vectors, and its stored file."""
        document = self.get_for_user(document_id, user_id)

        self._store.delete_document(user_id=user_id, document_id=document_id)

        stored = Path(document.stored_path)
        if stored.is_file():
            try:
                stored.unlink()
            except OSError:
                logger.warning("could not delete file %s", stored)

        try:
            self._db.delete(document)
            self._db.commit()
        except Exception:
            # The vectors and the file are already gone. A failure here leaves
            # a row that still lists and previews normally but can never be
            # retrieved again — invisible unless it is logged loudly.
            self._db.rollback()
            logger.critical(
                "document %s: vectors and file deleted but the database row "
                "survived. It will appear in listings and never be searchable.",
                document_id,
            )
            raise

        logger.info("deleted document id=%s user=%s", document_id, user_id)

    def count_for_user(self, user_id: int) -> int:
        """Total documents owned by a user."""
        return int(
            self._db.execute(
                select(func.count(Document.id)).where(Document.user_id == user_id)
            ).scalar_one()
        )

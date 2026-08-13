"""Aggregates for the dashboard. Every query is scoped to one user."""
from __future__ import annotations

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.models import ChatSession, Document, DocumentChunk, DocumentType
from app.schemas.chat import ChatSessionSummary
from app.schemas.dashboard import DashboardResponse
from app.schemas.document import DocumentResponse


class DashboardService:
    """Builds the dashboard payload in a fixed number of queries."""

    def __init__(self, db: Session) -> None:
        self._db = db

    def build(self, user_id: int) -> DashboardResponse:
        """Return counts and recent activity for one user."""
        by_type_rows = self._db.execute(
            select(Document.document_type, func.count(Document.id))
            .where(Document.user_id == user_id)
            .group_by(Document.document_type)
        ).all()
        by_type = {document_type.value: count for document_type, count in by_type_rows}

        total_chunks = int(
            self._db.execute(
                select(func.count(DocumentChunk.id)).where(DocumentChunk.user_id == user_id)
            ).scalar_one()
        )
        session_count = int(
            self._db.execute(
                select(func.count(ChatSession.id)).where(ChatSession.user_id == user_id)
            ).scalar_one()
        )

        recent_documents = list(
            self._db.execute(
                select(Document)
                .where(Document.user_id == user_id)
                .order_by(Document.upload_date.desc(), Document.id.desc())
                .limit(5)
            ).scalars().all()
        )
        recent_sessions = list(
            self._db.execute(
                select(ChatSession)
                .where(ChatSession.user_id == user_id)
                .order_by(ChatSession.created_at.desc(), ChatSession.id.desc())
                .limit(5)
            ).scalars().all()
        )

        return DashboardResponse(
            total_documents=sum(by_type.values()),
            resumes=by_type.get(DocumentType.RESUME.value, 0),
            job_descriptions=by_type.get(DocumentType.JOB_DESCRIPTION.value, 0),
            total_chunks=total_chunks,
            chat_sessions=session_count,
            documents_by_type=by_type,
            recent_documents=[DocumentResponse.model_validate(d) for d in recent_documents],
            recent_sessions=[ChatSessionSummary.model_validate(s) for s in recent_sessions],
        )

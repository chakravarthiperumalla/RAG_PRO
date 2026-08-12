"""Conversation persistence around the RAG chain."""
from __future__ import annotations

import logging
import time

from sqlalchemy import select
from sqlalchemy.orm import Session, selectinload

from app.core.exceptions import NotFoundError
from app.models import ChatMessage, ChatSession, User
from app.rag.chain import RAGChain
from app.schemas.chat import ChatRequest, ChatResponse, SourceResponse

logger = logging.getLogger(__name__)

_TITLE_MAX = 60


class ChatService:
    """Owns sessions, message history, and the call into the RAG chain."""

    def __init__(self, db: Session, chain: RAGChain) -> None:
        self._db = db
        self._chain = chain

    def ask(self, user: User, request: ChatRequest) -> ChatResponse:
        """Answer a question, persisting both turns and the citations."""
        session = (
            self.get_session(request.session_id, user.id)
            if request.session_id is not None
            else self._create_session(user.id, request.question)
        )

        self._db.add(ChatMessage(session_id=session.id, role="user", content=request.question))
        self._db.commit()

        started = time.perf_counter()
        result = self._chain.answer(
            user_id=user.id,
            question=request.question,
            document_types=(
                [document_type.value for document_type in request.document_types]
                if request.document_types
                else None
            ),
            document_ids=request.document_ids,
        )
        latency_ms = int((time.perf_counter() - started) * 1000)

        sources = [
            SourceResponse(
                index=source.index,
                document_id=source.document_id,
                filename=source.filename,
                page=source.page,
                section=source.section,
                chunk_id=source.chunk_id,
                similarity=source.similarity,
                content=source.content,
            )
            for source in result.sources
        ]

        assistant_message = ChatMessage(
            session_id=session.id,
            role="assistant",
            content=result.answer,
            sources=[source.model_dump() for source in sources],
            latency_ms=latency_ms,
        )
        self._db.add(assistant_message)
        self._db.commit()
        self._db.refresh(assistant_message)

        logger.info(
            "chat answered session=%s user=%s grounded=%s sources=%d in %dms",
            session.id, user.id, result.grounded, len(sources), latency_ms,
        )

        return ChatResponse(
            session_id=session.id,
            message_id=assistant_message.id,
            answer=result.answer,
            sources=sources,
            grounded=result.grounded,
            latency_ms=latency_ms,
        )

    def _create_session(self, user_id: int, first_question: str) -> ChatSession:
        """Open a conversation, titled from its opening question."""
        title = first_question.strip()
        if len(title) > _TITLE_MAX:
            title = title[: _TITLE_MAX - 1].rstrip() + "…"

        session = ChatSession(user_id=user_id, title=title or "New conversation")
        self._db.add(session)
        self._db.commit()
        self._db.refresh(session)
        return session

    def get_session(self, session_id: int, user_id: int) -> ChatSession:
        """Fetch one conversation with its messages, scoped to its owner."""
        session = self._db.execute(
            select(ChatSession)
            .options(selectinload(ChatSession.messages))
            .where(ChatSession.id == session_id, ChatSession.user_id == user_id)
        ).scalar_one_or_none()
        if session is None:
            raise NotFoundError("Chat session not found.", details={"session_id": session_id})
        return session

    def list_sessions(self, user_id: int) -> list[ChatSession]:
        """Return this user's conversations, newest first."""
        return list(
            self._db.execute(
                select(ChatSession)
                .where(ChatSession.user_id == user_id)
                .order_by(ChatSession.created_at.desc(), ChatSession.id.desc())
            ).scalars().all()
        )

    def delete_session(self, session_id: int, user_id: int) -> None:
        """Delete a conversation and its messages."""
        session = self.get_session(session_id, user_id)
        self._db.delete(session)
        self._db.commit()

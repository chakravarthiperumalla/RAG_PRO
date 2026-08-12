"""Chat routes. Thin: validate, delegate, return."""
from fastapi import APIRouter, status

from app.deps import Chain, CurrentUser, DbSession
from app.schemas.chat import (
    ChatRequest, ChatResponse, ChatSessionListResponse, ChatSessionResponse, ChatSessionSummary,
)
from app.services.chat_service import ChatService

router = APIRouter(prefix="/api/chat", tags=["chat"])


@router.post("", response_model=ChatResponse)
async def ask(
    payload: ChatRequest, current_user: CurrentUser, db: DbSession, chain: Chain
) -> ChatResponse:
    """Ask a question answered strictly from the user's uploaded documents."""
    return ChatService(db, chain).ask(current_user, payload)


@router.get("", response_model=ChatSessionListResponse)
async def list_sessions(
    current_user: CurrentUser, db: DbSession, chain: Chain
) -> ChatSessionListResponse:
    """List the user's conversations."""
    sessions = ChatService(db, chain).list_sessions(current_user.id)
    return ChatSessionListResponse(
        total=len(sessions),
        items=[ChatSessionSummary.model_validate(session) for session in sessions],
    )


@router.get("/{session_id}", response_model=ChatSessionResponse)
async def get_session(
    session_id: int, current_user: CurrentUser, db: DbSession, chain: Chain
) -> ChatSessionResponse:
    """Return one conversation with its full message history."""
    return ChatSessionResponse.model_validate(
        ChatService(db, chain).get_session(session_id, current_user.id)
    )


@router.delete("/{session_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_session(
    session_id: int, current_user: CurrentUser, db: DbSession, chain: Chain
) -> None:
    """Delete a conversation."""
    ChatService(db, chain).delete_session(session_id, current_user.id)

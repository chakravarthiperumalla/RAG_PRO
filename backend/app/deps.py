"""Shared FastAPI dependencies."""
from functools import lru_cache
from typing import Annotated, Optional

from fastapi import Depends
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy.orm import Session

from app.core.exceptions import AuthError
from app.core.security import decode_access_token
from app.database.session import get_db
from app.models import User
from app.rag.chain import RAGChain
from app.rag.embedder import get_embedder
from app.rag.llm import LLM, get_llm
from app.rag.retriever import Retriever
from app.rag.vector_store import VectorStore

_bearer = HTTPBearer(auto_error=False)

DbSession = Annotated[Session, Depends(get_db)]


def get_current_user(
    db: DbSession,
    credentials: Annotated[Optional[HTTPAuthorizationCredentials], Depends(_bearer)] = None,
) -> User:
    """Resolve the bearer token to an active user, or raise AuthError."""
    if credentials is None or not credentials.credentials:
        raise AuthError("Authentication credentials were not provided.")

    user_id = decode_access_token(credentials.credentials)
    user = db.get(User, user_id)
    if user is None or not user.is_active:
        raise AuthError("Token does not correspond to an active user.")
    return user


CurrentUser = Annotated[User, Depends(get_current_user)]


@lru_cache
def _vector_store_singleton() -> VectorStore:
    return VectorStore(embedder=get_embedder())


def get_vector_store() -> VectorStore:
    """Return the process-wide vector store. Overridden in tests."""
    return _vector_store_singleton()


Store = Annotated[VectorStore, Depends(get_vector_store)]


def get_llm_dependency() -> LLM:
    """Return the process-wide LLM. Overridden in tests."""
    return get_llm()


def get_chain(
    store: Annotated[VectorStore, Depends(get_vector_store)],
    llm: Annotated[LLM, Depends(get_llm_dependency)],
) -> RAGChain:
    """Assemble a RAG chain from the injected store and model."""
    return RAGChain(retriever=Retriever(store), llm=llm)


Chain = Annotated[RAGChain, Depends(get_chain)]

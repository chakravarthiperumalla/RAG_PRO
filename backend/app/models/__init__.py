"""Re-export every model so `Base.metadata` is complete on a single import."""
from app.models.analysis import AnalysisResult
from app.models.chat import ChatMessage, ChatSession
from app.models.document import Document, DocumentChunk, DocumentType, ProcessingStatus
from app.models.job import DocumentSkill, JobApplication, JobMatch, Skill
from app.models.user import User

__all__ = [
    "AnalysisResult",
    "ChatMessage",
    "ChatSession",
    "Document",
    "DocumentChunk",
    "DocumentSkill",
    "DocumentType",
    "JobApplication",
    "JobMatch",
    "ProcessingStatus",
    "Skill",
    "User",
]

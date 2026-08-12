"""Generic store for ATS, interview, and resume-improvement results."""
from __future__ import annotations

from datetime import datetime
from typing import Optional

from sqlalchemy import DateTime, ForeignKey, JSON, String, func
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class AnalysisResult(Base):
    """One analysis run. `analysis_type` is ats | interview | resume_improve."""

    __tablename__ = "analysis_results"

    id: Mapped[int] = mapped_column(primary_key=True, autoincrement=True)
    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), index=True, nullable=False
    )
    job_application_id: Mapped[Optional[int]] = mapped_column(
        ForeignKey("job_applications.id", ondelete="CASCADE"), nullable=True, index=True
    )
    analysis_type: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    payload: Mapped[dict] = mapped_column(JSON, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), nullable=False
    )

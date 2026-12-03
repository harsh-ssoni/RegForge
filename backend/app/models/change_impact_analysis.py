from datetime import datetime
from typing import Any

from sqlalchemy import JSON, DateTime, ForeignKey, Index, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.supabase_db.base import Base


class ChangeImpactAnalysis(Base):
    """One run of the change-impact engine for a commit or comparison.

    It is both the job record (status, attempts, Celery id) and the stored
    result, which Code Review and Test Generation read.
    """

    __tablename__ = "change_impact_analyses"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    project_id: Mapped[int] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )

    head_sha: Mapped[str] = mapped_column(String(40), nullable=False, index=True)
    # What the user asked to compare against; None means "the head's parent".
    requested_base_sha: Mapped[str | None] = mapped_column(String(40), nullable=True)
    # The commit actually compared against (filled in by the worker).
    base_sha: Mapped[str | None] = mapped_column(String(40), nullable=True)

    # commit | compare | pull_request
    source: Mapped[str] = mapped_column(String(20), nullable=False, default="commit", server_default="commit")
    pull_request_number: Mapped[int | None] = mapped_column(Integer, nullable=True)

    # queued | running | completed | failed
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="queued", server_default="queued", index=True)
    stage: Mapped[str | None] = mapped_column(String(30), nullable=True)

    celery_task_id: Mapped[str | None] = mapped_column(String(255), nullable=True, unique=True)
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=3, server_default="3")

    summary: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    result: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)
    failure_reason: Mapped[str | None] = mapped_column(Text, nullable=True)

    created_by_user_id: Mapped[int | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), nullable=True
    )
    started_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    completed_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), nullable=False)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), server_default=func.now(), onupdate=func.now(), nullable=False
    )


Index(
    "ix_change_impact_analyses_project_head",
    ChangeImpactAnalysis.project_id,
    ChangeImpactAnalysis.head_sha,
    ChangeImpactAnalysis.created_at,
)

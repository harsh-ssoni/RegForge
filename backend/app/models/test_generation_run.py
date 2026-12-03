from datetime import datetime
from typing import Any

from sqlalchemy import JSON, DateTime, ForeignKey, Integer, String, Text, func
from sqlalchemy.orm import Mapped, mapped_column

from app.supabase_db.base import Base


class TestGenerationRun(Base):
    """Generated tests for one change-impact analysis, run in the sandbox
    against the commit before and after the change.

    Both the job record (status, stage, progress, attempts) and the result.
    """

    __tablename__ = "test_generation_runs"
    __test__ = False  # not a pytest test class

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    project_id: Mapped[int] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    impact_analysis_id: Mapped[int] = mapped_column(
        ForeignKey("change_impact_analyses.id", ondelete="CASCADE"), nullable=False, index=True
    )
    head_sha: Mapped[str] = mapped_column(String(40), nullable=False)
    base_sha: Mapped[str | None] = mapped_column(String(40), nullable=True)

    # The candidate target ids that were asked for.
    target_ids: Mapped[list[str] | None] = mapped_column(JSON, nullable=True)

    # queued | running | completed | failed
    status: Mapped[str] = mapped_column(String(20), nullable=False, default="queued", server_default="queued", index=True)
    stage: Mapped[str | None] = mapped_column(String(30), nullable=True)
    # {"done": int, "total": int, "label": str}
    progress: Mapped[dict[str, Any] | None] = mapped_column(JSON, nullable=True)

    celery_task_id: Mapped[str | None] = mapped_column(String(255), nullable=True, unique=True)
    attempt_count: Mapped[int] = mapped_column(Integer, nullable=False, default=0, server_default="0")
    max_attempts: Mapped[int] = mapped_column(Integer, nullable=False, default=2, server_default="2")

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

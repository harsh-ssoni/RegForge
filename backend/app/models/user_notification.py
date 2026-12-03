from datetime import datetime

from sqlalchemy import DateTime, ForeignKey, Integer, String, Text, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.supabase_db.base import Base


class UserNotification(Base):
    """Server-side record of a notification delivered to a user.

    This is the source of truth for the mobile Alerts screen. Push delivery
    via FCM is best-effort on top of it: if the phone was offline or push is
    not configured, the notification is still listed in the app.
    """

    __tablename__ = "user_notifications"
    __table_args__ = (UniqueConstraint("dedupe_key", name="uq_user_notifications_dedupe_key"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )

    # documentation_ready | documentation_failed
    type: Mapped[str] = mapped_column(String(40), nullable=False)
    title: Mapped[str] = mapped_column(String(200), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)

    project_id: Mapped[int | None] = mapped_column(
        ForeignKey("projects.id", ondelete="CASCADE"), nullable=True, index=True
    )
    documentation_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    version_id: Mapped[int | None] = mapped_column(Integer, nullable=True)
    repository_name: Mapped[str | None] = mapped_column(String(255), nullable=True)

    # Guarantees at most one notification per event, even if a Celery task
    # is retried or redelivered (e.g. "doc-version-42-ready").
    dedupe_key: Mapped[str] = mapped_column(String(120), nullable=False)

    read_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    push_sent_count: Mapped[int] = mapped_column(
        Integer, nullable=False, default=0, server_default="0"
    )
    push_error: Mapped[str | None] = mapped_column(String(255), nullable=True)

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now(), index=True
    )

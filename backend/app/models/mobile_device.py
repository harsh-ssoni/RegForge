from datetime import datetime

from sqlalchemy import Boolean, DateTime, ForeignKey, Integer, String, UniqueConstraint, func
from sqlalchemy.orm import Mapped, mapped_column

from app.supabase_db.base import Base


class MobileDevice(Base):
    """A Firebase Cloud Messaging registration token owned by one user.

    A token identifies one app install. It is re-registered on every app
    start and on token refresh, and deactivated when FCM reports it invalid
    or the user signs out on that device.
    """

    __tablename__ = "mobile_devices"
    __table_args__ = (UniqueConstraint("fcm_token", name="uq_mobile_devices_fcm_token"),)

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    # FCM tokens are opaque strings, typically ~160 chars; allow headroom.
    fcm_token: Mapped[str] = mapped_column(String(512), nullable=False)

    # android | ios
    platform: Mapped[str] = mapped_column(String(20), nullable=False)
    app_version: Mapped[str | None] = mapped_column(String(40), nullable=True)

    is_active: Mapped[bool] = mapped_column(
        Boolean, nullable=False, default=True, server_default="true", index=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )
    last_seen_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, server_default=func.now()
    )

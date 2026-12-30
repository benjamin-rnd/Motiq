from sqlalchemy import ForeignKey, ForeignKeyConstraint, Index
from sqlalchemy.orm import Mapped, mapped_column

from database import Base

class User(Base):
    __tablename__ = "users"

    user_id: Mapped[str] = mapped_column(primary_key=True)
    app_id: Mapped[str] = mapped_column(primary_key=True)
    first_seen: Mapped[str]

class Session(Base):
    __tablename__ = "sessions"

    session_id: Mapped[str] = mapped_column(primary_key=True)
    user_id: Mapped[str]
    app_id: Mapped[str]
    last_event_at: Mapped[str]

    # NULL until they arrive, which can be after other events of the session or never.
    started_at: Mapped[str | None]
    ended_at: Mapped[str | None]
    device_model: Mapped[str | None]
    os_version: Mapped[str | None]
    app_version: Mapped[str | None]
    color_scheme: Mapped[str | None]
    orientation: Mapped[str | None]
    connectivity: Mapped[str | None]
    accessibility_features: Mapped[str | None]

    __table_args__ = (
        ForeignKeyConstraint(["user_id", "app_id"], ["users.user_id", "users.app_id"], ondelete="CASCADE"),
        Index("ix_sessions_user_id_app_id", "user_id", "app_id"),
        Index("ix_sessions_app_id_last_event_at", "app_id", "last_event_at"),
        Index("ix_sessions_last_event_at", "last_event_at"),
    )

class Event(Base):
    __tablename__ = "events"

    event_id: Mapped[str] = mapped_column(primary_key=True)
    session_id: Mapped[str] = mapped_column(ForeignKey("sessions.session_id", ondelete="CASCADE"), index=True)
    event_name: Mapped[str]
    timestamp: Mapped[str] = mapped_column(index=True)
    received_at: Mapped[str]
    properties: Mapped[str]

    __table_args__ = (
        Index("ix_events_event_name_timestamp", "event_name", "timestamp"),
    )

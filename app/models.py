from __future__ import annotations

from datetime import datetime

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    func,
    true,
)

from sqlalchemy.orm import (
    Mapped,
    mapped_column,
    relationship,
)

from app.database import Base


class User(Base):
    """Store registered users."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(
        primary_key=True
    )

    username: Mapped[str] = mapped_column(
        String(50),
        unique=True,
        nullable=False
    )

    email: Mapped[str] = mapped_column(
        String(255),
        unique=True,
        nullable=False
    )

    hashed_password: Mapped[str] = mapped_column(
        String(255),
        nullable=False
    )

    is_active: Mapped[bool] = mapped_column(
        Boolean,
        default=True,
        server_default=true(),
        nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        server_default=func.now(),
        nullable=False
    )

    # Rooms created by this user
    created_rooms: Mapped[list[Room]] = relationship(
        back_populates="creator",
        passive_deletes="all"
    )

    # Rooms joined by this user
    memberships: Mapped[list[RoomMember]] = relationship(
        back_populates="user",
        passive_deletes="all"
    )

    # Messages sent by this user
    messages: Mapped[list[Message]] = relationship(
        back_populates="sender",
        passive_deletes="all"
    )

class Room(Base):
    """Store chat room information."""

    __tablename__ = "rooms"

    id: Mapped[int] = mapped_column(
        primary_key=True
    )

    name: Mapped[str] = mapped_column(
        String(100),
        unique=True,
        nullable=False
    )

    description: Mapped[str | None] = mapped_column(
        Text,
        nullable=True
    )

    created_by: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        server_default=func.now(),
        nullable=False
    )

    # User who created this room
    creator: Mapped[User] = relationship(
        back_populates="created_rooms"
    )

    # Users who joined this room
    memberships: Mapped[list[RoomMember]] = relationship(
        back_populates="room",
        passive_deletes="all"
    )

    # Messages belonging to this room
    messages: Mapped[list[Message]] = relationship(
        back_populates="room",
        passive_deletes="all"
    )


class RoomMember(Base):
    """Store user memberships in chat rooms."""

    __tablename__ = "room_members"

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="CASCADE"),
        primary_key=True
    )

    room_id: Mapped[int] = mapped_column(
        ForeignKey("rooms.id", ondelete="CASCADE"),
        primary_key=True,
        index=True
    )

    joined_at: Mapped[datetime] = mapped_column(
        DateTime,
        server_default=func.now(),
        nullable=False
    )

    # User associated with this membership
    user: Mapped[User] = relationship(
        back_populates="memberships"
    )

    # Room associated with this membership
    room: Mapped[Room] = relationship(
        back_populates="memberships"
    )

class Message(Base):
    """Store persistent chat messages."""

    __tablename__ = "messages"

    __table_args__ = (

        # Prevent empty or excessively long messages
        CheckConstraint(
            "length(trim(content)) > 0 AND length(content) <= 2000",
            name="ck_messages_content_length"
        ),

        # Support room-specific message history queries
        Index(
            "ix_messages_room_id_id",
            "room_id",
            "id"
        ),
    )

    id: Mapped[int] = mapped_column(
        primary_key=True
    )

    user_id: Mapped[int] = mapped_column(
        ForeignKey("users.id", ondelete="RESTRICT"),
        nullable=False,
        index=True
    )

    room_id: Mapped[int] = mapped_column(
        ForeignKey("rooms.id", ondelete="RESTRICT"),
        nullable=False
    )

    content: Mapped[str] = mapped_column(
        Text,
        nullable=False
    )

    created_at: Mapped[datetime] = mapped_column(
        DateTime,
        server_default=func.now(),
        nullable=False
    )

    # User who sent the message
    sender: Mapped[User] = relationship(
        back_populates="messages"
    )

    # Room containing the message
    room: Mapped[Room] = relationship(
        back_populates="messages"
    )
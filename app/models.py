"""
SQLAlchemy ORM models.

Categories/status are plain strings (validated by the Pydantic schemas, not
a native Postgres ENUM type) so the allowed values can evolve later without
an ALTER TYPE migration - fine for a single-owner admin dashboard "for now".
"""
from __future__ import annotations

import datetime as dt

from sqlalchemy import (
    Boolean,
    DateTime,
    ForeignKey,
    Integer,
    LargeBinary,
    String,
    Text,
    func,
)
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database import Base

MESSAGE_CATEGORIES = (
    "general-inquiry",
    "research-collaboration",
    "speaking-invitation",
    "technical-support",
    "employment",
    "other",
)
MESSAGE_STATUSES = ("unread", "read", "archived", "spam")


class User(Base):
    """The dashboard's admin users. Only one exists to start (seeded via
    scripts/seed_admin.py); only an is_owner user can create/delete others."""

    __tablename__ = "users"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    email: Mapped[str] = mapped_column(String(255), unique=True, index=True, nullable=False)
    hashed_password: Mapped[str] = mapped_column(String(255), nullable=False)
    is_owner: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)
    is_active: Mapped[bool] = mapped_column(Boolean, default=True, nullable=False)

    # DB-backed brute-force protection (see app/config.py for why this isn't
    # an in-memory rate limiter).
    failed_login_attempts: Mapped[int] = mapped_column(Integer, default=0, nullable=False)
    locked_until: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    # Rotated on every successful login/refresh; invalidating this value
    # (bumping it) instantly revokes all outstanding refresh tokens for the
    # user, e.g. after a password change.
    token_version: Mapped[int] = mapped_column(Integer, default=0, nullable=False)

    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())
    last_login_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)


class ContactMessage(Base):
    """A contact-form submission. Field names/shape are deliberately close to
    the mock data in the frontend's src/data/mockMessages.js so the Pydantic
    response schema can map to it almost 1:1."""

    __tablename__ = "contact_messages"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    name: Mapped[str] = mapped_column(String(200), nullable=False)
    email: Mapped[str] = mapped_column(String(255), nullable=False, index=True)
    subject: Mapped[str] = mapped_column(String(300), nullable=False)
    message: Mapped[str] = mapped_column(Text, nullable=False)
    category: Mapped[str] = mapped_column(String(50), default="general-inquiry", nullable=False)

    status: Mapped[str] = mapped_column(String(20), default="unread", nullable=False, index=True)
    replied: Mapped[bool] = mapped_column(Boolean, default=False, nullable=False)

    source: Mapped[str] = mapped_column(String(200), default="Contact Form - benyeogorosenwe.com")
    ip_address: Mapped[str | None] = mapped_column(String(64), nullable=True)
    user_agent: Mapped[str | None] = mapped_column(String(500), nullable=True)

    notes: Mapped[str | None] = mapped_column(Text, nullable=True)
    notes_updated_at: Mapped[dt.datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)

    created_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), server_default=func.now(), index=True)

    replies: Mapped[list["Reply"]] = relationship(
        back_populates="message", cascade="all, delete-orphan", order_by="Reply.sent_at"
    )


class Reply(Base):
    """One entry in a message's conversation history - either a sent reply
    or a saved (unsent) draft."""

    __tablename__ = "replies"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    message_id: Mapped[int] = mapped_column(ForeignKey("contact_messages.id", ondelete="CASCADE"), index=True)
    type: Mapped[str] = mapped_column(String(10), nullable=False)  # "reply" | "draft"

    sender: Mapped[str] = mapped_column(String(200), nullable=False)
    to_email: Mapped[str] = mapped_column(String(255), nullable=False)
    cc: Mapped[str | None] = mapped_column(String(500), nullable=True)
    bcc: Mapped[str | None] = mapped_column(String(500), nullable=True)
    subject: Mapped[str] = mapped_column(String(300), nullable=False)
    body: Mapped[str] = mapped_column(Text, nullable=False)

    sent_at: Mapped[dt.datetime] = mapped_column(DateTime(timezone=True), server_default=func.now())

    message: Mapped["ContactMessage"] = relationship(back_populates="replies")
    attachments: Mapped[list["ReplyAttachment"]] = relationship(
        back_populates="reply", cascade="all, delete-orphan"
    )


class ReplyAttachment(Base):
    """A file attached to a reply. Stored directly in Postgres (bytea) - fine
    at this scale; move to object storage (S3/Vercel Blob) if attachment
    volume grows meaningfully."""

    __tablename__ = "reply_attachments"

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    reply_id: Mapped[int] = mapped_column(ForeignKey("replies.id", ondelete="CASCADE"), index=True)

    filename: Mapped[str] = mapped_column(String(255), nullable=False)
    content_type: Mapped[str] = mapped_column(String(150), nullable=False)
    size_bytes: Mapped[int] = mapped_column(Integer, nullable=False)
    data: Mapped[bytes] = mapped_column(LargeBinary, nullable=False)

    reply: Mapped["Reply"] = relationship(back_populates="attachments")

"""Pydantic request/response models."""
from __future__ import annotations

import datetime as dt
import re
from typing import Literal

from pydantic import BaseModel, EmailStr, Field, field_validator

MessageStatus = Literal["unread", "read", "archived", "spam"]
MessageCategory = Literal[
    "general-inquiry",
    "research-collaboration",
    "speaking-invitation",
    "technical-support",
    "employment",
    "other",
]


def validate_password_strength(password: str) -> str:
    if len(password) < 10:
        raise ValueError("Password must be at least 10 characters long")
    if not re.search(r"[A-Za-z]", password):
        raise ValueError("Password must contain at least one letter")
    if not re.search(r"\d", password):
        raise ValueError("Password must contain at least one number")
    return password


# ---------------------------------------------------------------- Auth ----
class LoginIn(BaseModel):
    email: EmailStr
    password: str


class ChangePasswordIn(BaseModel):
    current_password: str
    new_password: str

    @field_validator("new_password")
    @classmethod
    def _check_strength(cls, v: str) -> str:
        return validate_password_strength(v)


class UserOut(BaseModel):
    id: str
    email: str
    isOwner: bool
    isActive: bool
    createdAt: dt.datetime
    lastLoginAt: dt.datetime | None


class MeOut(UserOut):
    pass


# --------------------------------------------------------------- Users ----
class UserCreateIn(BaseModel):
    email: EmailStr
    password: str
    is_owner: bool = False

    @field_validator("password")
    @classmethod
    def _check_strength(cls, v: str) -> str:
        return validate_password_strength(v)


# ------------------------------------------------------------- Contact ----
class ContactSubmitIn(BaseModel):
    """Matches exactly what src/components/layout/Contact.jsx already sends -
    no frontend changes needed for the public contact form."""

    name: str = Field(min_length=1, max_length=200)
    email: EmailStr
    message: str = Field(min_length=1, max_length=10_000)


# ------------------------------------------------------------ Messages ----
class AttachmentOut(BaseModel):
    id: str
    filename: str
    contentType: str
    sizeBytes: int


class ReplyOut(BaseModel):
    id: str
    type: Literal["reply", "draft"]
    sender: str
    to: str
    cc: str | None
    bcc: str | None
    subject: str
    body: str
    sentAt: dt.datetime
    attachments: list[AttachmentOut] = []


class MessageOut(BaseModel):
    id: str
    name: str
    email: str
    subject: str
    message: str
    category: str
    date: dt.datetime
    status: str
    replyStatus: Literal["replied", "not-replied"]
    source: str
    ipAddress: str | None
    browser: str | None
    notes: str | None
    notesUpdatedAt: dt.datetime | None
    replies: list[ReplyOut] = []


class MessageStatsOut(BaseModel):
    total: int
    unread: int
    replied: int
    archived: int


class StatusUpdateIn(BaseModel):
    status: MessageStatus


class BulkStatusUpdateIn(BaseModel):
    ids: list[int]
    status: MessageStatus


class BulkDeleteIn(BaseModel):
    ids: list[int]


class NotesUpdateIn(BaseModel):
    notes: str = Field(max_length=10_000)

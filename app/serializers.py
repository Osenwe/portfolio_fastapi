"""Converts ORM objects to the Pydantic *Out schemas (handles the field
renames/derivations - e.g. `replied: bool` -> `replyStatus: str` - that a
plain from_attributes mapping can't do)."""
from __future__ import annotations

from app.models import ContactMessage, Reply, ReplyAttachment, User
from app.schemas import AttachmentOut, MessageOut, ReplyOut, UserOut


def serialize_user(user: User) -> UserOut:
    return UserOut(
        id=str(user.id),
        email=user.email,
        isOwner=user.is_owner,
        isActive=user.is_active,
        createdAt=user.created_at,
        lastLoginAt=user.last_login_at,
    )


def serialize_attachment(attachment: ReplyAttachment) -> AttachmentOut:
    return AttachmentOut(
        id=str(attachment.id),
        filename=attachment.filename,
        contentType=attachment.content_type,
        sizeBytes=attachment.size_bytes,
    )


def serialize_reply(reply: Reply) -> ReplyOut:
    return ReplyOut(
        id=str(reply.id),
        type=reply.type,
        sender=reply.sender,
        to=reply.to_email,
        cc=reply.cc,
        bcc=reply.bcc,
        subject=reply.subject,
        body=reply.body,
        sentAt=reply.sent_at,
        attachments=[serialize_attachment(a) for a in reply.attachments],
    )


def serialize_message(message: ContactMessage) -> MessageOut:
    return MessageOut(
        id=str(message.id),
        name=message.name,
        email=message.email,
        subject=message.subject,
        message=message.message,
        category=message.category,
        date=message.created_at,
        status=message.status,
        replyStatus="replied" if message.replied else "not-replied",
        source=message.source,
        ipAddress=message.ip_address,
        browser=message.user_agent,
        notes=message.notes,
        notesUpdatedAt=message.notes_updated_at,
        replies=[serialize_reply(r) for r in message.replies],
    )

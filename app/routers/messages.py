from __future__ import annotations

import datetime as dt

from fastapi import APIRouter, Depends, File, Form, HTTPException, UploadFile, status
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.config import get_settings
from app.database import get_db
from app.deps import get_current_user, get_current_user_csrf_protected
from app.email_service import EmailAttachment, send_email
from app.models import ContactMessage, Reply, ReplyAttachment, User
from app.schemas import BulkDeleteIn, BulkStatusUpdateIn, MessageOut, MessageStatsOut, NotesUpdateIn, StatusUpdateIn
from app.serializers import serialize_message

router = APIRouter(prefix="/api/admin/messages", tags=["messages"])
settings = get_settings()

MESSAGE_LOAD_OPTIONS = (selectinload(ContactMessage.replies).selectinload(Reply.attachments),)


async def _get_message_or_404(db: AsyncSession, message_id: int) -> ContactMessage:
    result = await db.execute(
        select(ContactMessage).where(ContactMessage.id == message_id).options(*MESSAGE_LOAD_OPTIONS)
    )
    message = result.scalar_one_or_none()
    if message is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Message not found")
    return message


@router.get("", response_model=list[MessageOut])
async def list_messages(db: AsyncSession = Depends(get_db), _user: User = Depends(get_current_user)):
    result = await db.execute(
        select(ContactMessage).options(*MESSAGE_LOAD_OPTIONS).order_by(ContactMessage.created_at.desc())
    )
    return [serialize_message(m) for m in result.scalars().all()]


@router.get("/stats", response_model=MessageStatsOut)
async def message_stats(db: AsyncSession = Depends(get_db), _user: User = Depends(get_current_user)):
    total = await db.scalar(select(func.count()).select_from(ContactMessage))
    unread = await db.scalar(select(func.count()).select_from(ContactMessage).where(ContactMessage.status == "unread"))
    replied = await db.scalar(select(func.count()).select_from(ContactMessage).where(ContactMessage.replied.is_(True)))
    archived = await db.scalar(
        select(func.count()).select_from(ContactMessage).where(ContactMessage.status == "archived")
    )
    return MessageStatsOut(total=total or 0, unread=unread or 0, replied=replied or 0, archived=archived or 0)


@router.patch("/bulk/status", response_model=list[MessageOut])
async def bulk_update_status(
    payload: BulkStatusUpdateIn,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(get_current_user_csrf_protected),
):
    if not payload.ids:
        return []
    result = await db.execute(
        select(ContactMessage).where(ContactMessage.id.in_(payload.ids)).options(*MESSAGE_LOAD_OPTIONS)
    )
    messages = list(result.scalars().all())
    for message in messages:
        message.status = payload.status
    await db.commit()
    for message in messages:
        await db.refresh(message, attribute_names=["status"])
    return [serialize_message(m) for m in messages]


@router.delete("/bulk")
async def bulk_delete_messages(
    payload: BulkDeleteIn,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(get_current_user_csrf_protected),
):
    if not payload.ids:
        return {"success": True, "deleted": 0}
    result = await db.execute(select(ContactMessage).where(ContactMessage.id.in_(payload.ids)))
    messages = list(result.scalars().all())
    for message in messages:
        await db.delete(message)
    await db.commit()
    return {"success": True, "deleted": len(messages)}


@router.get("/{message_id}", response_model=MessageOut)
async def get_message(
    message_id: int, db: AsyncSession = Depends(get_db), _user: User = Depends(get_current_user)
):
    message = await _get_message_or_404(db, message_id)
    return serialize_message(message)


@router.patch("/{message_id}/status", response_model=MessageOut)
async def update_status(
    message_id: int,
    payload: StatusUpdateIn,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(get_current_user_csrf_protected),
):
    message = await _get_message_or_404(db, message_id)
    message.status = payload.status
    await db.commit()
    await db.refresh(message)
    return serialize_message(message)


@router.patch("/{message_id}/notes", response_model=MessageOut)
async def update_notes(
    message_id: int,
    payload: NotesUpdateIn,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(get_current_user_csrf_protected),
):
    message = await _get_message_or_404(db, message_id)
    message.notes = payload.notes
    message.notes_updated_at = dt.datetime.now(dt.timezone.utc)
    await db.commit()
    await db.refresh(message)
    return serialize_message(message)


@router.delete("/{message_id}", status_code=status.HTTP_204_NO_CONTENT)
async def delete_message(
    message_id: int,
    db: AsyncSession = Depends(get_db),
    _user: User = Depends(get_current_user_csrf_protected),
):
    message = await _get_message_or_404(db, message_id)
    await db.delete(message)
    await db.commit()


async def _handle_reply_or_draft(
    message_id: int,
    reply_type: str,
    to: str,
    subject: str,
    body: str,
    cc: str | None,
    bcc: str | None,
    files: list[UploadFile],
    user: User,
    db: AsyncSession,
) -> MessageOut:
    message = await _get_message_or_404(db, message_id)

    file_payloads: list[tuple[str, str, bytes]] = []
    total_size = 0
    for upload in files:
        if not upload.filename:
            continue
        content = await upload.read()
        total_size += len(content)
        if total_size > settings.max_attachment_total_mb * 1024 * 1024:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"Attachments exceed the {settings.max_attachment_total_mb}MB limit",
            )
        file_payloads.append((upload.filename, upload.content_type or "application/octet-stream", content))

    reply = Reply(
        message_id=message.id,
        type=reply_type,
        sender=user.email,
        to_email=to,
        cc=cc or None,
        bcc=bcc or None,
        subject=subject,
        body=body,
    )
    # Explicitly set to [] (even when there are no files) rather than leaving
    # the collection untouched: once `reply` is persistent, an untouched
    # relationship collection triggers a real lazy-load SELECT on next
    # access, which fails outside an async-safe context (MissingGreenlet).
    # Setting it up-front - even empty - marks it as already-loaded.
    reply.attachments = [
        ReplyAttachment(filename=filename, content_type=content_type, size_bytes=len(content), data=content)
        for filename, content_type, content in file_payloads
    ]
    db.add(reply)

    if reply_type == "reply":
        message.replied = True
        await send_email(
            to=to,
            subject=subject,
            body=body,
            cc=cc or None,
            bcc=bcc or None,
            attachments=[EmailAttachment(f, ct, d) for f, ct, d in file_payloads],
        )

    await db.commit()
    # Populate server-generated fields (id, sent_at) on the objects we
    # already have in memory. Deliberately NOT re-querying the message here:
    # since `message` was already loaded (with its `replies` collection
    # eager-loaded as empty) earlier in this same session, a second SELECT
    # for the same PK returns that same identity-mapped instance without
    # SQLAlchemy re-running the selectinload for `replies` - the response
    # would silently omit the reply we just created.
    # Restricted to scalar columns on purpose - a full refresh() would also
    # try to reload the `attachments` relationship, which could attempt a
    # lazy-load outside of an async-safe context.
    await db.refresh(reply, attribute_names=["id", "sent_at"])
    message.replies.append(reply)
    return serialize_message(message)


@router.post("/{message_id}/reply", response_model=MessageOut)
async def reply_to_message(
    message_id: int,
    to: str = Form(...),
    subject: str = Form(...),
    body: str = Form(...),
    cc: str = Form(""),
    bcc: str = Form(""),
    files: list[UploadFile] = File(default=[]),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user_csrf_protected),
):
    return await _handle_reply_or_draft(message_id, "reply", to, subject, body, cc, bcc, files, user, db)


@router.post("/{message_id}/draft", response_model=MessageOut)
async def save_draft(
    message_id: int,
    to: str = Form(...),
    subject: str = Form(...),
    body: str = Form(""),
    cc: str = Form(""),
    bcc: str = Form(""),
    files: list[UploadFile] = File(default=[]),
    db: AsyncSession = Depends(get_db),
    user: User = Depends(get_current_user_csrf_protected),
):
    return await _handle_reply_or_draft(message_id, "draft", to, subject, body, cc, bcc, files, user, db)

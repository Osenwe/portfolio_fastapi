"""
Public contact-form endpoint. Deliberately kept at the exact same path and
response shape (`{success, message}` / `{success, errors}`) that the old
Django backend used, so src/components/layout/Contact.jsx on the frontend
needs zero changes - only NEXT_PUBLIC_API_URL needs to point here instead.
"""
from __future__ import annotations

import datetime as dt
import logging

from fastapi import APIRouter, BackgroundTasks, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi import Depends

from app.database import get_db
from app.email_service import send_contact_autoresponder
from app.models import ContactMessage
from app.schemas import ContactSubmitIn

logger = logging.getLogger("contact")

router = APIRouter(prefix="/api/contact", tags=["contact"])

# DB-backed (not in-memory) for the same reason login lockout is DB-backed -
# Vercel's serverless functions share no process memory between invocations.
RATE_LIMIT_MAX_SUBMISSIONS = 5
RATE_LIMIT_WINDOW_MINUTES = 10


def _client_ip(request: Request) -> str | None:
    forwarded = request.headers.get("x-forwarded-for")
    if forwarded:
        return forwarded.split(",")[0].strip()
    if request.client:
        return request.client.host
    return None


def _default_subject(message: str) -> str:
    trimmed = message.strip().replace("\n", " ")
    if len(trimmed) <= 80:
        return trimmed or "New contact form submission"
    return trimmed[:77] + "..."


async def _send_autoresponder_background(email: str, name: str) -> None:
    """Runs after the HTTP response has already been sent (see BackgroundTasks
    below) - a slow or hanging SMTP call must never make the visitor's
    browser wait, which was the previous bug (contact form felt slow, and
    could outright fail if Gmail SMTP was slow enough to hit Vercel's
    function timeout)."""
    try:
        await send_contact_autoresponder(email, name)
    except Exception:
        logger.exception("Failed to send contact autoresponder to %s", email)


@router.post("/submit/", status_code=status.HTTP_201_CREATED)
async def submit_contact_form(
    payload: ContactSubmitIn,
    request: Request,
    background_tasks: BackgroundTasks,
    db: AsyncSession = Depends(get_db),
):
    client_ip = _client_ip(request)

    if client_ip:
        window_start = dt.datetime.now(dt.timezone.utc) - dt.timedelta(minutes=RATE_LIMIT_WINDOW_MINUTES)
        recent_count = await db.scalar(
            select(func.count())
            .select_from(ContactMessage)
            .where(ContactMessage.ip_address == client_ip, ContactMessage.created_at >= window_start)
        )
        if (recent_count or 0) >= RATE_LIMIT_MAX_SUBMISSIONS:
            return JSONResponse(
                status_code=status.HTTP_429_TOO_MANY_REQUESTS,
                content={
                    "success": False,
                    "errors": {"non_field_errors": ["Too many submissions - please try again later."]},
                },
            )

    contact_message = ContactMessage(
        name=payload.name,
        email=str(payload.email).lower().strip(),
        subject=_default_subject(payload.message),
        message=payload.message,
        category="general-inquiry",
        source="Contact Form - benyeogorosenwe.com",
        ip_address=client_ip,
        user_agent=request.headers.get("user-agent"),
    )
    db.add(contact_message)
    await db.commit()

    # Scheduled to run after the response below is sent - the visitor never
    # waits on the SMTP round-trip. A failed/unconfigured autoresponder still
    # never affects the form submission itself, which already succeeded.
    background_tasks.add_task(_send_autoresponder_background, contact_message.email, contact_message.name)

    return JSONResponse(
        status_code=status.HTTP_201_CREATED,
        content={
            "success": True,
            "message": "Thank you for your message! I will get back to you soon.",
        },
    )

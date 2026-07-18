"""
Public contact-form endpoint. Deliberately kept at the exact same path and
response shape (`{success, message}` / `{success, errors}`) that the old
Django backend used, so src/components/layout/Contact.jsx on the frontend
needs zero changes - only NEXT_PUBLIC_API_URL needs to point here instead.
"""
from __future__ import annotations

import logging

from fastapi import APIRouter, Request, status
from fastapi.responses import JSONResponse
from sqlalchemy.ext.asyncio import AsyncSession
from fastapi import Depends

from app.database import get_db
from app.email_service import send_contact_autoresponder
from app.models import ContactMessage
from app.schemas import ContactSubmitIn

logger = logging.getLogger("contact")

router = APIRouter(prefix="/api/contact", tags=["contact"])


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


@router.post("/submit/", status_code=status.HTTP_201_CREATED)
async def submit_contact_form(payload: ContactSubmitIn, request: Request, db: AsyncSession = Depends(get_db)):
    contact_message = ContactMessage(
        name=payload.name.strip(),
        email=str(payload.email).lower().strip(),
        subject=_default_subject(payload.message),
        message=payload.message.strip(),
        category="general-inquiry",
        source="Contact Form - benyeogorosenwe.com",
        ip_address=_client_ip(request),
        user_agent=request.headers.get("user-agent"),
    )
    db.add(contact_message)
    await db.commit()

    # A failed/unconfigured autoresponder must never fail the form submission
    # itself - the message is already saved at this point regardless.
    try:
        await send_contact_autoresponder(contact_message.email, contact_message.name)
    except Exception:
        logger.exception("Failed to send contact autoresponder to %s", contact_message.email)

    return JSONResponse(
        status_code=status.HTTP_201_CREATED,
        content={
            "success": True,
            "message": "Thank you for your message! I will get back to you soon.",
        },
    )

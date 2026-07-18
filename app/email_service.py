"""
Email delivery via Gmail SMTP, sending as benyeogorosenwe@gmail.com for both
the contact-form autoresponder and manual admin replies (both call
send_email() below - there's only one send path in the whole app).

Requires SMTP_USERNAME / SMTP_PASSWORD to be set (see app/config.py and
README.md for how to generate a Gmail App Password). If they're not set,
send_email() logs instead of sending and returns False, so the rest of the
app (saving the message/reply to the DB) still works even before email is
configured.

smtplib is blocking I/O, so the actual send happens in a worker thread via
asyncio.to_thread() to avoid stalling the event loop.
"""
from __future__ import annotations

import asyncio
import logging
import smtplib
from dataclasses import dataclass
from email.mime.application import MIMEApplication
from email.mime.multipart import MIMEMultipart
from email.mime.text import MIMEText
from email.utils import formataddr

from app.config import get_settings

logger = logging.getLogger("email_service")
settings = get_settings()

SMTP_HOST = "smtp.gmail.com"
SMTP_PORT = 465  # SSL


@dataclass
class EmailAttachment:
    filename: str
    content_type: str
    data: bytes


def _split_recipients(value: str | None) -> list[str]:
    if not value:
        return []
    return [addr.strip() for addr in value.split(",") if addr.strip()]


def _send_sync(
    to: list[str],
    cc: list[str],
    bcc: list[str],
    subject: str,
    body: str,
    attachments: list[EmailAttachment],
) -> None:
    message = MIMEMultipart()
    message["From"] = formataddr((settings.smtp_from_name, settings.smtp_username))
    message["To"] = ", ".join(to)
    if cc:
        message["Cc"] = ", ".join(cc)
    message["Subject"] = subject
    message.attach(MIMEText(body, "plain"))

    for attachment in attachments:
        part = MIMEApplication(attachment.data, Name=attachment.filename)
        part["Content-Disposition"] = f'attachment; filename="{attachment.filename}"'
        message.attach(part)

    all_recipients = [*to, *cc, *bcc]

    with smtplib.SMTP_SSL(SMTP_HOST, SMTP_PORT) as server:
        server.login(settings.smtp_username, settings.smtp_password)
        server.sendmail(settings.smtp_username, all_recipients, message.as_string())


async def send_email(
    to: str,
    subject: str,
    body: str,
    cc: str | None = None,
    bcc: str | None = None,
    attachments: list[EmailAttachment] | None = None,
) -> bool:
    to_list = _split_recipients(to)
    cc_list = _split_recipients(cc)
    bcc_list = _split_recipients(bcc)

    if not settings.email_configured:
        logger.warning(
            "SMTP not configured - logging instead of sending: to=%s cc=%s bcc=%s subject=%r",
            to_list,
            cc_list,
            bcc_list,
            subject,
        )
        return False

    try:
        await asyncio.to_thread(_send_sync, to_list, cc_list, bcc_list, subject, body, attachments or [])
        return True
    except Exception:
        logger.exception("Failed to send email to %s", to_list)
        return False


async def send_contact_autoresponder(to: str, name: str) -> bool:
    """Called right after a contact-form submission is saved. Failure here
    must never break the form submission itself - see routers/contact.py,
    which wraps this in a try/except."""
    return await send_email(
        to=to,
        subject="Thanks for reaching out",
        body=(
            f"Hi {name},\n\n"
            "I have received your message and will get back to you as soon as possible.\n\n"
            "Best,\nAndrew Benyeogor"
        ),
    )

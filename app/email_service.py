"""
Email delivery - currently a STUB. No email provider has been chosen yet, so
this logs what *would* be sent instead of actually sending it. Every caller
in this codebase (contact-form autoresponder, admin replies) goes through
this one function, so wiring up a real provider later is a one-file change.

TODO(email): once you pick a provider, replace the body of send_email()
below. Two common options:

  1. Resend (recommended - simple API, good serverless/Vercel fit):
       pip install resend
       import resend
       resend.api_key = settings.resend_api_key
       resend.Emails.send({
           "from": "Andrew Benyeogor <hello@benyeogorosenwe.com>",
           "to": [to], "cc": cc, "bcc": bcc,
           "subject": subject, "text": body,
           "attachments": [{"filename": a.filename, "content": a.data} for a in attachments],
       })

  2. Gmail SMTP (App Password required, 2FA must be on for the account):
       import smtplib
       from email.mime.multipart import MIMEMultipart
       ... build a MIMEMultipart message, attach files via MIMEApplication,
       then smtplib.SMTP_SSL("smtp.gmail.com", 465).login(...).send_message(...)

Either way, add the relevant secret(s) to app/config.py + .env(.example) -
never hardcode credentials here.
"""
from __future__ import annotations

import logging
from dataclasses import dataclass

logger = logging.getLogger("email_service")


@dataclass
class EmailAttachment:
    filename: str
    content_type: str
    data: bytes


async def send_email(
    to: str,
    subject: str,
    body: str,
    cc: str | None = None,
    bcc: str | None = None,
    attachments: list[EmailAttachment] | None = None,
) -> bool:
    """Returns True if the email was "sent" (currently: successfully logged).
    Callers should not assume delivery actually happened until a real
    provider is wired up - see the module docstring."""
    attachment_names = [a.filename for a in (attachments or [])]
    logger.info(
        "EMAIL STUB - would send: to=%s cc=%s bcc=%s subject=%r attachments=%s",
        to,
        cc,
        bcc,
        subject,
        attachment_names,
    )
    return True


async def send_contact_autoresponder(to: str, name: str) -> bool:
    """Not currently called anywhere (auto-reply on contact submit was
    explicitly deferred) - wired up and ready for when you want it. Call this
    from routers/contact.py's submit handler once you're ready to enable it."""
    return await send_email(
        to=to,
        subject="Thanks for reaching out",
        body=(
            f"Hi {name},\n\n"
            "Thanks for your message - I've received it and will get back to you soon.\n\n"
            "Best,\nAndrew Benyeogor"
        ),
    )

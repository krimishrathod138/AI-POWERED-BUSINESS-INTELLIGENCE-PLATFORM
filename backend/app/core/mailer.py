"""Outgoing email over SMTP (standard library only). Used for password-reset links.

Sending is disabled when SMTP_HOST is empty. Message bodies contain secrets (reset links), so neither the body nor
the token is ever logged – only the outcome.
"""
from __future__ import annotations

import logging
import smtplib
import ssl
from email.message import EmailMessage
from urllib.parse import quote

from app.core.config import get_settings

log = logging.getLogger("insightiq.mail")


def enabled() -> bool:
    return bool(get_settings().smtp_host)


def send(to: str, subject: str, text: str) -> bool:
    """Send a plain-text email. Returns False (and logs the error class only) when sending fails."""
    s = get_settings()
    if not s.smtp_host:
        return False
    msg = EmailMessage()
    msg["From"], msg["To"], msg["Subject"] = s.smtp_from, to, subject
    msg.set_content(text)
    try:
        if s.smtp_security == "ssl":
            server: smtplib.SMTP = smtplib.SMTP_SSL(s.smtp_host, s.smtp_port, timeout=15, context=ssl.create_default_context())
        else:
            server = smtplib.SMTP(s.smtp_host, s.smtp_port, timeout=15)
        with server:
            if s.smtp_security == "starttls":
                server.starttls(context=ssl.create_default_context())
            if s.smtp_username:
                server.login(s.smtp_username, s.smtp_password)
            server.send_message(msg)
        log.info("email sent: %s", subject)
        return True
    except (OSError, smtplib.SMTPException) as e:
        log.error("email sending failed: %s", type(e).__name__)
        return False


def send_password_reset(to: str, token: str) -> bool:
    s = get_settings()
    link = f"{s.frontend_url.rstrip('/')}/reset-password?token={quote(token)}"
    text = (
        f"Someone asked to reset the password for your {s.app_name} account.\n\n"
        f"Open this link to choose a new password (valid for {s.password_reset_minutes} minutes):\n{link}\n\n"
        "If you didn't ask for this, you can ignore this email; your password stays the same."
    )
    return send(to, f"Reset your {s.app_name} password", text)

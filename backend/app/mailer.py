"""Outgoing e-mail for the report/notification workflows (the Access Outlook sends).

Configured with SMTP_HOST, SMTP_PORT (587 = STARTTLS, 465 = TLS), SMTP_USERNAME, SMTP_PASSWORD and
SMTP_FROM. Until those are set, every caller returns a clear 503 naming them - nothing pretends to
send. The send itself is plain smtplib so no new dependency ships."""
from __future__ import annotations

import logging
import smtplib
from email.message import EmailMessage

from .config import settings

log = logging.getLogger("mclabor.mail")


def configured() -> bool:
    return bool((settings.smtp_host or "").strip() and (settings.smtp_from or "").strip())


MISSING = "E-mail is not configured: set SMTP_HOST, SMTP_PORT, SMTP_USERNAME, SMTP_PASSWORD and SMTP_FROM."


def send(recipients: list[str], subject: str, body: str,
         attachment: tuple[str, bytes, str, str] | None = None) -> None:
    """Sends one message; attachment = (filename, data, maintype, subtype). Raises on failure."""
    msg = EmailMessage()
    msg["From"] = settings.smtp_from
    msg["To"] = ", ".join(recipients)
    msg["Subject"] = subject
    msg.set_content(body)
    if attachment is not None:
        name, data, maintype, subtype = attachment
        msg.add_attachment(data, maintype=maintype, subtype=subtype, filename=name)
    port = int(settings.smtp_port or 587)
    if port == 465:
        with smtplib.SMTP_SSL(settings.smtp_host, port, timeout=30) as s:
            if settings.smtp_username:
                s.login(settings.smtp_username, settings.smtp_password or "")
            s.send_message(msg)
    else:
        with smtplib.SMTP(settings.smtp_host, port, timeout=30) as s:
            if settings.smtp_starttls:
                s.starttls()
            if settings.smtp_username:
                s.login(settings.smtp_username, settings.smtp_password or "")
            s.send_message(msg)
    log.info("mail: sent '%s' to %s (%s attachment)", subject, len(recipients), "with" if attachment else "no")

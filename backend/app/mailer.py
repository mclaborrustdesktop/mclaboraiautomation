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


def office_bcc() -> list[str]:
    """SendOutlookMessage: Nz(DLookup("BCCEmail", "SettingsBE"), "") split on ";" - added to every Outlook send."""
    try:
        from sqlalchemy import select

        from . import models as m
        from .database import SessionLocal
        with SessionLocal() as s:
            v = s.execute(select(m.SettingsBE.BCCEmail).order_by(m.SettingsBE.SettingsBEID)).scalars().first()
        return [x.strip() for x in (v or "").split(";") if x.strip()]
    except Exception:  # noqa: BLE001 - no SettingsBE row / table: no BCC
        return []


def send(recipients: list[str], subject: str, body: str,
         attachment: tuple[str, bytes, str, str] | None = None, html: str | None = None, sender: str | None = None,
         cc: list[str] | None = None, bcc: list[str] | None = None,
         attachments: list[tuple[str, bytes, str, str]] | None = None) -> None:
    """Sends one message; attachment = (filename, data, maintype, subtype); html = an HTML body
    (the Access 'embed the report' send) shown instead of the plain text; sender = the Access
    SendOutlookMessage 'send on behalf of' mailbox, which the website sets as Reply-To (the SMTP
    account stays the From address, so the provider does not reject the message). Raises on failure."""
    msg = EmailMessage()
    msg["From"] = settings.smtp_from
    if sender:
        msg["Reply-To"] = sender
    msg["To"] = ", ".join(recipients)
    if cc:
        msg["Cc"] = ", ".join(cc)   # SendOutlookMessage strCC
    blind = list(dict.fromkeys([*(bcc or []), *office_bcc()]))
    if blind:
        msg["Bcc"] = ", ".join(blind)   # SettingsBE.BCCEmail (+ the caller's BCC); smtplib removes the header when sending
    msg["Subject"] = subject
    msg.set_content(body)
    if html is not None:
        msg.add_alternative(html, subtype="html")
    if attachment is not None:
        name, data, maintype, subtype = attachment
        msg.add_attachment(data, maintype=maintype, subtype=subtype, filename=name)
    for name, data, maintype, subtype in attachments or []:   # SendOutlookMessage AttachmentFullPath: the further files of the ';' list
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

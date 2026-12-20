"""Optional SMTP delivery for the app's existing in-app notifications.

Email is deliberately opt-in: the app continues to work with only SQLite when
TEAMMATCH_SMTP_HOST is not configured. Set the SMTP variables in the deployment
environment to deliver notifications to users who supplied an email address.
"""
import os
import smtplib
from email.message import EmailMessage

import db


def _setting(name, default=""):
    return os.environ.get(name, default).strip()


def smtp_configured():
    return bool(_setting("TEAMMATCH_SMTP_HOST") and _setting("TEAMMATCH_SMTP_FROM"))


def send_email(recipient, subject, body):
    """Send one plain-text email; return True when it was handed to SMTP."""
    if not smtp_configured() or not recipient:
        return False
    host = _setting("TEAMMATCH_SMTP_HOST")
    port = int(_setting("TEAMMATCH_SMTP_PORT", "587"))
    username = _setting("TEAMMATCH_SMTP_USERNAME")
    password = _setting("TEAMMATCH_SMTP_PASSWORD")
    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = _setting("TEAMMATCH_SMTP_FROM")
    message["To"] = recipient
    message.set_content(body)
    with smtplib.SMTP(host, port, timeout=15) as server:
        if _setting("TEAMMATCH_SMTP_USE_TLS", "1").lower() not in {"0", "false", "no"}:
            server.starttls()
        if username:
            server.login(username, password)
        server.send_message(message)
    return True


def send_notification_emails(user_ids, title, body):
    """Best-effort email fan-out. In-app notifications remain the source of truth."""
    if not smtp_configured():
        return {"sent": 0, "failed": 0, "configured": False}
    sent = failed = 0
    for item in db.get_email_addresses(user_ids):
        try:
            if send_email(item["email"], title, body):
                sent += 1
        except (OSError, smtplib.SMTPException, ValueError):
            failed += 1
    return {"sent": sent, "failed": failed, "configured": True}

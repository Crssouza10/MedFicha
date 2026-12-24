from __future__ import annotations

import json
import smtplib
import ssl
from email.message import EmailMessage
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from app.config import get_settings
from app.normalization import normalize_email

TOKEN_URL = "https://oauth2.googleapis.com/token"
SMTP_HOST = "smtp.gmail.com"
SMTP_PORT = 587


def _gmail_access_token() -> str:
    settings = get_settings()
    values = {
        "client_id": settings.gmail_client_id,
        "client_secret": settings.gmail_client_secret,
        "refresh_token": settings.gmail_refresh_token,
        "grant_type": "refresh_token",
    }
    request = Request(
        TOKEN_URL,
        data=urlencode(values).encode("ascii"),
        headers={"Content-Type": "application/x-www-form-urlencoded"},
        method="POST",
    )
    with urlopen(request, timeout=10) as response:
        result = json.loads(response.read().decode("utf-8"))
    access_token = result.get("access_token")
    if not isinstance(access_token, str) or not access_token:
        raise ValueError("Google did not issue an access token.")
    return access_token


def send_transactional_email(recipient: str, subject: str, body: str) -> bool:
    """Send only application access messages. Never log tokens, credentials or message bodies."""
    settings = get_settings()
    sender = normalize_email(settings.smtp_username)
    destination = normalize_email(recipient)
    if not settings.gmail_delivery_configured or not sender or not destination:
        return False
    if settings.app_env.strip().lower() == "development":
        allowed = normalize_email(settings.email_test_recipient)
        if not allowed or destination != allowed or sender != allowed:
            return False

    message = EmailMessage()
    message["Subject"] = subject
    message["From"] = sender
    message["To"] = destination
    message.set_content(body)
    try:
        access_token = _gmail_access_token()
        auth_string = f"user={sender}\x01auth=Bearer {access_token}\x01\x01".encode("utf-8")
        with smtplib.SMTP(SMTP_HOST, SMTP_PORT, timeout=10) as server:
            server.ehlo()
            server.starttls(context=ssl.create_default_context())
            server.ehlo()
            server.auth("XOAUTH2", lambda _challenge: auth_string)
            server.send_message(message)
        return True
    except Exception:
        return False

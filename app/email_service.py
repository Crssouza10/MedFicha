from __future__ import annotations

import base64
import json
from email.message import EmailMessage
from urllib.parse import urlencode
from urllib.request import Request, urlopen

from app.config import get_settings
from app.normalization import normalize_email

TOKEN_URL = "https://oauth2.googleapis.com/token"
GMAIL_SEND_URL = "https://gmail.googleapis.com/gmail/v1/users/me/messages/send"
GMAIL_SEND_SCOPE = "https://www.googleapis.com/auth/gmail.send"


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
    granted_scopes = set(str(result.get("scope") or "").split())
    if not isinstance(access_token, str) or not access_token:
        raise ValueError("Google did not issue an access token.")
    if granted_scopes != {GMAIL_SEND_SCOPE}:
        raise ValueError("Google access token does not have the exact Gmail send scope.")
    return access_token


def _raw_message(sender: str, recipient: str, subject: str, body: str) -> str:
    message = EmailMessage()
    message["From"] = sender
    message["To"] = recipient
    message["Subject"] = subject
    message.set_content(body)
    return base64.urlsafe_b64encode(message.as_bytes()).decode("ascii").rstrip("=")


def send_transactional_email(recipient: str, subject: str, body: str) -> bool:
    """Send application messages through Gmail API without logging message data."""
    settings = get_settings()
    sender = normalize_email(settings.gmail_sender_email)
    requested_destination = normalize_email(recipient)
    if (
        not settings.gmail_delivery_configured
        or not sender
        or not requested_destination
    ):
        return False

    destination = requested_destination
    if settings.app_env.strip().lower() == "development":
        allowed_recipient = normalize_email(settings.email_test_recipient)
        if not allowed_recipient:
            return False
        is_synthetic_address = requested_destination.endswith(
            ("@example.test", "@medficha.test")
        )
        if requested_destination != allowed_recipient and not is_synthetic_address:
            return False
        # Synthetic account messages route to the single owner-approved inbox.
        destination = allowed_recipient

    try:
        access_token = _gmail_access_token()
        request = Request(
            GMAIL_SEND_URL,
            data=json.dumps(
                {"raw": _raw_message(sender, destination, subject, body)}
            ).encode("utf-8"),
            headers={
                "Authorization": f"Bearer {access_token}",
                "Content-Type": "application/json",
            },
            method="POST",
        )
        with urlopen(request, timeout=10) as response:
            return 200 <= response.status < 300
    except Exception:
        # Provider errors can include request details; keep secrets and tokens out of logs.
        return False

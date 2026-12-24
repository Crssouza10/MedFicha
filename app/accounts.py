from __future__ import annotations

import secrets
from datetime import timedelta

from app.config import get_settings
from app.email_service import send_transactional_email
from app.models import utc_now

TEMPORARY_PASSWORD_TTL = timedelta(hours=24)


def generate_temporary_password() -> str:
    return "".join(str(secrets.randbelow(10)) for _ in range(12))


def send_temporary_access_email(email: str, temporary_password: str, *, account_type: str) -> bool:
    settings = get_settings()
    base_url = settings.public_app_url.rstrip("/")
    if not base_url:
        return False
    body = (
        f"Uma conta {account_type} do MEDFICHA foi preparada para este endereço.\n\n"
        f"Acesse {base_url} e entre com este e-mail e a senha provisória enviada.\n"
        f"Senha provisória: {temporary_password}\n\n"
        "A senha expira em 24 horas e deve ser trocada no primeiro acesso. "
        "Se você não reconhece esta conta, ignore esta mensagem e contate a clínica."
    )
    return send_transactional_email(
        email,
        "Acesso inicial ao MEDFICHA",
        body,
    )

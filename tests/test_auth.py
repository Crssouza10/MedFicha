from datetime import datetime, timedelta, timezone

from sqlalchemy.orm import Session

from app import api as api_module
from app.models import AuditEvent, AuthSession, PasswordResetToken, User
from app.security import hash_password, hash_token, verify_password


def test_login_me_and_logout_revoke_session(api_client, db_session: Session):
    user = User(
        email="owner@example.test",
        full_name="Usuário Sintético",
        password_hash=hash_password("correct-horse-battery-staple"),
    )
    db_session.add(user)
    db_session.commit()

    response = api_client.post(
        "/api/v1/auth/login",
        json={"email": "OWNER@example.test", "password": "correct-horse-battery-staple"},
    )
    assert response.status_code == 200
    token = response.json()["access_token"]
    assert len(token) >= 40
    headers = {"Authorization": f"Bearer {token}"}

    me_response = api_client.get("/api/v1/auth/me", headers=headers)
    assert me_response.status_code == 200
    assert me_response.json()["email"] == "owner@example.test"

    logout_response = api_client.post("/api/v1/auth/logout", headers=headers)
    assert logout_response.status_code == 204
    assert api_client.get("/api/v1/auth/me", headers=headers).status_code == 401
    assert db_session.query(AuditEvent).count() == 2


def test_invalid_password_returns_generic_unauthorized(api_client, db_session: Session):
    user = User(
        email="owner@example.test",
        full_name="Usuário Sintético",
        password_hash=hash_password("correct-horse-battery-staple"),
    )
    db_session.add(user)
    db_session.commit()

    response = api_client.post(
        "/api/v1/auth/login",
        json={"email": "owner@example.test", "password": "incorrect"},
    )
    assert response.status_code == 401
    assert response.json()["detail"] == "E-mail ou senha inválidos."


def test_invalid_email_is_rejected(api_client):
    response = api_client.post(
        "/api/v1/auth/login",
        json={"email": "not-an-email", "password": "some-password"},
    )
    assert response.status_code == 422


def test_password_reset_request_is_generic_and_token_is_single_use(api_client, db_session, monkeypatch):
    user = User(
        email="reset-owner@example.test",
        full_name="Usuário Sintético",
        password_hash=hash_password("original-synthetic-password"),
    )
    db_session.add(user)
    db_session.flush()
    session = AuthSession(
        user_id=user.id,
        token_hash=hash_token("existing-session-token"),
        expires_at=datetime.now(timezone.utc) + timedelta(hours=1),
    )
    db_session.add(session)
    db_session.commit()

    delivered = []
    monkeypatch.setattr(api_module, "send_password_reset_email", lambda email, token: delivered.append((email, token)))
    known = api_client.post(
        "/api/v1/auth/password-reset/request", json={"email": "RESET-OWNER@example.test"}
    )
    unknown = api_client.post(
        "/api/v1/auth/password-reset/request", json={"email": "missing@example.test"}
    )
    assert known.status_code == 200
    assert known.json() == unknown.json()
    assert len(delivered) == 1

    raw_token = delivered[0][1]
    assert raw_token not in known.text
    stored = db_session.query(PasswordResetToken).one()
    assert stored.token_hash == hash_token(raw_token)
    assert stored.token_hash != raw_token
    expiry = stored.expires_at
    if expiry.tzinfo is None:
        expiry = expiry.replace(tzinfo=timezone.utc)
    now = datetime.now(timezone.utc)
    assert now + timedelta(minutes=19) <= expiry <= now + timedelta(minutes=21)

    mismatch = api_client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": raw_token, "email": "wrong@example.test", "new_password": "new-synthetic-password-2026"},
    )
    assert mismatch.status_code == 400
    db_session.refresh(user)
    db_session.refresh(stored)
    assert stored.used_at is None
    assert verify_password("original-synthetic-password", user.password_hash)

    confirmed = api_client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": raw_token, "email": user.email, "new_password": "new-synthetic-password-2026"},
    )
    assert confirmed.status_code == 200
    assert confirmed.json()["email"] == user.email
    assert verify_password("new-synthetic-password-2026", user.password_hash)
    db_session.refresh(session)
    assert session.revoked_at is not None
    assert stored.used_at is not None
    replay = api_client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": raw_token, "email": user.email, "new_password": "another-synthetic-password-2026"},
    )
    assert replay.status_code == 400


def test_invalid_recovery_request_does_not_return_secret_inputs(api_client):
    short_password = "S3gredo!"
    short_token = "token-curto-sintetico"
    response = api_client.post(
        "/api/v1/auth/password-reset/confirm",
        json={"token": short_token, "email": "inválido", "new_password": short_password},
    )
    assert response.status_code == 422
    assert all("input" not in item for item in response.json()["detail"])
    assert short_token not in response.text and short_password not in response.text

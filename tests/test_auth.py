from sqlalchemy.orm import Session

from app.models import AuditEvent, User
from app.security import hash_password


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
    assert response.json()["detail"] == "Invalid email or password."


def test_invalid_email_is_rejected(api_client):
    response = api_client.post(
        "/api/v1/auth/login",
        json={"email": "not-an-email", "password": "some-password"},
    )
    assert response.status_code == 422

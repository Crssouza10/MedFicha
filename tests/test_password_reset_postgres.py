"""Password recovery across independent connections and a synthetic pre-deploy."""

import os
import secrets
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select, update
from sqlalchemy.orm import Session

from app import api
from app.database import get_db
from app.main import app
from app.models import AuditEvent, Clinic, PasswordResetToken, User
from app.security import hash_token, verify_password
from scripts.seed_development import ensure_synthetic_records

POSTGRES_URL = os.getenv("TEST_POSTGRES_URL")


@pytest.mark.skipif(not POSTGRES_URL, reason="PostgreSQL integration database is not configured.")
def test_recovery_preserves_bound_owner_and_new_password_through_predeploy(monkeypatch):
    suffix = uuid4().hex[:12]
    canary = {
        "clinic_name": f"Clínica sintética R3 {suffix}",
        "admin_email": f"r3-{suffix}@medficha.test",
        "admin_name": "Administrador sintético R3",
        "admin_password": secrets.token_urlsafe(30),
        "attendant_email": f"r3-other-{suffix}@medficha.test",
        "attendant_name": "Atendente sintético R3",
        "attendant_password": secrets.token_urlsafe(30),
    }
    new_password = secrets.token_urlsafe(30)
    engine = create_engine(POSTGRES_URL, hide_parameters=True)
    independent_engine = create_engine(POSTGRES_URL, hide_parameters=True)
    clinic_id = user_id = None

    def isolated_api_session():
        with Session(engine, autoflush=False, expire_on_commit=False) as db:
            yield db

    def check(condition, message):
        if not condition:
            pytest.fail(message, pytrace=False)

    def login(client, email, password):
        return client.post("/api/v1/auth/login", json={"email": email, "password": password})

    def memberships(client, token):
        return client.get("/api/v1/auth/memberships", headers={"Authorization": f"Bearer {token}"})

    app.dependency_overrides[get_db] = isolated_api_session
    delivered = []
    monkeypatch.setattr(api, "send_password_reset_email", lambda email, token: delivered.append((email, token)) or True)
    try:
        with Session(independent_engine) as db:
            clinic_id, user_id, *_ = ensure_synthetic_records(db, **canary)
        email = canary["admin_email"]
        with TestClient(app) as client:
            old_session = login(client, email, canary["admin_password"])
            assert old_session.status_code == 200
            old_token = old_session.json()["access_token"]
            check(memberships(client, old_token).status_code == 200, "Initial session unavailable.")

            requested = client.post("/api/v1/auth/password-reset/request", json={"email": email})
            assert requested.status_code == 200
            (recipient, reset_token), = delivered
            assert recipient == email
            reset = {"token": reset_token, "email": canary["attendant_email"], "new_password": new_password}
            with Session(independent_engine) as db:
                other = db.scalar(select(User).where(User.email == canary["attendant_email"]))
                other_id = other.id
                linked_user = db.scalar(select(PasswordResetToken.user_id).where(
                    PasswordResetToken.token_hash == hash_token(reset_token)
                ))
                assert linked_user == user_id
            check(client.post("/api/v1/auth/password-reset/confirm", json=reset).status_code == 400,
                  "Invalid recovery confirmation must be rejected.")
            reset["email"] = email
            confirmed = client.post("/api/v1/auth/password-reset/confirm", json=reset)
            assert confirmed.status_code == 200
            assert confirmed.json()["email"] == email
            with Session(independent_engine) as db:
                credential = db.get(User, user_id)
                check(verify_password(new_password, credential.password_hash), "The new credential was not persisted.")
                check(not verify_password(canary["admin_password"], credential.password_hash), "The old credential persisted.")
                check(verify_password(canary["attendant_password"], db.get(User, other_id).password_hash),
                      "The unrelated account changed.")
                used_at = db.scalar(select(PasswordResetToken.used_at).where(
                    PasswordResetToken.token_hash == hash_token(reset_token)
                ))
                assert used_at is not None
                assert db.scalar(select(AuditEvent.actor_user_id).where(
                    AuditEvent.action == "auth.password_reset", AuditEvent.actor_user_id == user_id
                )) == user_id

            check(client.post("/api/v1/auth/password-reset/confirm", json=reset).status_code == 400,
                  "Invalid recovery confirmation must be rejected.")
            check(memberships(client, old_token).status_code == 401, "The old session was not revoked.")
            check(login(client, email, canary["admin_password"]).status_code == 401, "The old credential still works.")
            signed_in = login(client, email, new_password)
            assert signed_in.status_code == 200
            assert signed_in.json()["user"]["id"] == str(user_id)

        with Session(independent_engine) as db:
            seeded_clinic_id, seeded_user_id, *_ = ensure_synthetic_records(db, **canary)
            assert (seeded_clinic_id, seeded_user_id) == (clinic_id, user_id)
            check(verify_password(new_password, db.get(User, user_id).password_hash), "The seed changed the credential.")

        with TestClient(app) as restarted_client:
            signed_in = login(restarted_client, email, new_password)
            assert signed_in.status_code == 200
            assert signed_in.json()["user"]["id"] == str(user_id)
            profile = memberships(restarted_client, signed_in.json()["access_token"])
            assert profile.status_code == 200
            assert [(item["clinic_id"], item["role"]) for item in profile.json()] == [(str(clinic_id), "owner")]
            check(login(restarted_client, email, canary["admin_password"]).status_code == 401,
                  "The old credential worked after the seed.")
    finally:
        app.dependency_overrides.pop(get_db, None)
        if clinic_id is not None:
            with Session(independent_engine) as db:
                db.execute(update(Clinic).where(Clinic.id == clinic_id).values(is_active=False))
                db.execute(update(User).where(
                    User.email.in_([canary["admin_email"], canary["attendant_email"]])
                ).values(is_active=False))
                db.commit()
        independent_engine.dispose()
        engine.dispose()

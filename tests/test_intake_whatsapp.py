import os
from concurrent.futures import ThreadPoolExecutor
from threading import Event
from urllib.parse import urlsplit
from uuid import uuid4

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine, select
from sqlalchemy.orm import Session

from app import api, config
from app.database import get_db
from app.main import app
from app.models import Anamnesis, AuditEvent, ClinicMembership, PublicIntakeToken
from app.security import hash_token
from tests.helpers import create_client, create_member
from tests.test_intake_links import setup_intake

NOTICE = "O envio da Ficha de Anamnese pelo WhatsApp será realizado exclusivamente no ambiente de Produção."
PRODUCTION_URL = "https://medficha.example.test"
POSTGRES_URL = os.getenv("TEST_POSTGRES_URL")


def set_config(monkeypatch, env, flag, url=PRODUCTION_URL):
    monkeypatch.delenv("APP_ENV", raising=False)
    monkeypatch.delenv("WHATSAPP_ENABLED", raising=False)
    if env is not None:
        monkeypatch.setenv("APP_ENV", env)
    if flag is not None:
        monkeypatch.setenv("WHATSAPP_ENABLED", flag)
    settings = config.Settings(_env_file=None, PUBLIC_APP_URL=url)
    monkeypatch.setattr(config, "get_settings", lambda: settings)


@pytest.mark.parametrize(("env", "flag"), [
    ("development", "true"),
    ("homologation", "true"),
    ("production", "false"),
    ("production", None),
    ("production", "yes"),
    ("unknown", "true"),
    ("", "true"),
    (None, "true"),
])
def test_whatsapp_gate_blocks_before_transport_or_persistence(api_client, db_session, monkeypatch, env, flag):
    clinic, customer, headers = setup_intake(db_session, api_client)
    set_config(monkeypatch, env, flag)

    def forbidden(*args, **kwargs):
        pytest.fail("The denied path entered provider initialization or token creation.", pytrace=False)

    monkeypatch.setattr(api, "get_intake_whatsapp_sender", forbidden)
    monkeypatch.setattr(api, "issue_intake_link", forbidden)
    response = api_client.post(f"/api/v1/clinics/{clinic.id}/intake-whatsapp", headers=headers, json={
        "client_id": str(customer.id), "request_id": str(uuid4()), "APP_ENV": "production", "WHATSAPP_ENABLED": True,
    })
    assert response.status_code == 403
    assert response.json() == {"detail": NOTICE}
    assert db_session.scalar(select(Anamnesis.id)) is None
    assert db_session.scalar(select(PublicIntakeToken.id)) is None
    assert db_session.scalar(select(AuditEvent.id).where(AuditEvent.action.like("intake.whatsapp_%"))) is None


@pytest.mark.parametrize(("adapter", "url"), [(False, PRODUCTION_URL), (True, api.DEVELOPMENT_INTAKE_ORIGIN)])
def test_flag_does_not_activate_an_unconfigured_or_development_destination(
    api_client, db_session, monkeypatch, adapter, url
):
    clinic, customer, headers = setup_intake(db_session, api_client)
    set_config(monkeypatch, "production", "true", url)

    def forbidden(*args):
        pytest.fail("Invalid configuration reached the WhatsApp transport.", pytrace=False)

    monkeypatch.setattr(api, "get_intake_whatsapp_sender", lambda: forbidden if adapter else None)
    response = api_client.post(f"/api/v1/clinics/{clinic.id}/intake-whatsapp", headers=headers, json={
        "client_id": str(customer.id), "request_id": str(uuid4()),
    })
    assert response.status_code == 503
    assert db_session.scalar(select(PublicIntakeToken.id)) is None


@pytest.fixture
def pg_intake():
    if not POSTGRES_URL:
        pytest.skip("PostgreSQL integration database is not configured.")
    engine = create_engine(POSTGRES_URL, hide_parameters=True)

    def db_dependency():
        with Session(engine, expire_on_commit=False) as session:
            yield session

    app.dependency_overrides[get_db] = db_dependency
    try:
        with Session(engine, expire_on_commit=False) as db, TestClient(app) as client:
            clinic, customer, headers = setup_intake(db, client, owner_email=f"whatsapp-{uuid4().hex}@example.test")
            customer.phone = "+55(55)98765-4321"
            membership = db.scalar(select(ClinicMembership).where(ClinicMembership.clinic_id == clinic.id))
            membership.role = "attendant"
            db.commit()
            yield client, db, clinic, customer, headers
    finally:
        app.dependency_overrides.pop(get_db, None)
        engine.dispose()


def test_allowed_path_uses_server_phone_and_blocks_concurrent_dispatch(pg_intake, monkeypatch):
    client, db, clinic, customer, headers = pg_intake
    other_clinic, _ = create_member(db)
    other = create_client(db, other_clinic.id)
    entered, release = Event(), Event()
    sends = []
    set_config(monkeypatch, "production", "true")

    def fake_sender(phone, url):
        sends.append((phone, url))
        entered.set()
        return release.wait(10)

    monkeypatch.setattr(api, "get_intake_whatsapp_sender", lambda: fake_sender)
    path = f"/api/v1/clinics/{clinic.id}/intake-whatsapp"

    def send(key, customer_id=customer.id, *, target=path):
        return client.post(target, headers=headers, json={
            "client_id": str(customer_id), "request_id": str(key), "phone": "+55(11)90000-0000",
        })

    foreign_status = send(uuid4(), other.id).status_code
    foreign_clinic_status = send(uuid4(), other.id, target=f"/api/v1/clinics/{other_clinic.id}/intake-whatsapp").status_code
    assert foreign_status == foreign_clinic_status == 404
    assert not sends

    key = uuid4()
    with ThreadPoolExecutor(max_workers=2) as executor:
        in_flight = executor.submit(send, key)
        try:
            assert entered.wait(7)
            duplicate = executor.submit(send, uuid4()).result(timeout=7)
            assert duplicate.status_code == 409
        finally:
            release.set()
        accepted = in_flight.result(timeout=7)
    assert accepted.status_code == 200
    assert accepted.json() == {"message": "Ficha enviada com sucesso ao celular (55) 98765-4321."}
    replay_status = send(key).status_code
    assert replay_status == 409
    assert len(sends) == 1
    phone, url = sends[0]
    assert phone == customer.phone
    parts = urlsplit(url)
    assert parts.hostname == "medficha.example.test" and parts.scheme == "https" and parts.path == "/"
    token = parts.fragment.removeprefix("intake=")
    intake = client.get("/api/v1/public/intake", headers={"Authorization": f"Intake {token}"})
    assert intake.status_code == 200
    db.expire_all()
    token_id = db.scalar(select(PublicIntakeToken.anamnesis_id).where(PublicIntakeToken.token_hash == hash_token(token)))
    ficha = db.get(Anamnesis, token_id)
    assert ficha.client_id == customer.id and ficha.clinic_id == clinic.id and ficha.status == "sent"
    actions = set(db.scalars(select(AuditEvent.action).where(
        AuditEvent.clinic_id == clinic.id, AuditEvent.action.like("intake.whatsapp_%")
    )))
    assert actions == {"intake.whatsapp_requested", "intake.whatsapp_accepted"}


def test_production_route_rejects_missing_phone_and_unauthorized_role(pg_intake, monkeypatch):
    client, db, clinic, customer, headers = pg_intake
    set_config(monkeypatch, "production", "true")

    def forbidden(*args):
        pytest.fail("An invalid or unauthorized client reached the provider.", pytrace=False)

    monkeypatch.setattr(api, "get_intake_whatsapp_sender", lambda: forbidden)
    customer.phone = None
    db.commit()
    path = f"/api/v1/clinics/{clinic.id}/intake-whatsapp"
    data = {"client_id": str(customer.id), "request_id": str(uuid4())}
    missing = client.post(path, headers=headers, json=data)
    assert missing.status_code == 422
    membership = db.scalar(select(ClinicMembership).where(ClinicMembership.clinic_id == clinic.id))
    membership.role = "professional"
    db.commit()
    denied = client.post(path, headers=headers, json=data)
    assert denied.status_code == 403
    assert db.scalar(select(PublicIntakeToken.id).where(PublicIntakeToken.clinic_id == clinic.id)) is None


@pytest.mark.parametrize("uncertain", [False, True])
def test_provider_failure_has_no_success_and_retry_is_controlled(pg_intake, monkeypatch, uncertain):
    client, db, clinic, customer, headers = pg_intake
    sends = []
    set_config(monkeypatch, "production", "true")

    def fake_sender(phone, url):
        sends.append(phone)
        if uncertain:
            raise TimeoutError
        return False

    monkeypatch.setattr(api, "get_intake_whatsapp_sender", lambda: fake_sender)
    path = f"/api/v1/clinics/{clinic.id}/intake-whatsapp"
    payload = {"client_id": str(customer.id), "request_id": str(uuid4())}
    failure = client.post(path, headers=headers, json=payload)
    assert failure.status_code == 502
    assert "sucesso" not in failure.json()["detail"]
    access = db.scalar(select(PublicIntakeToken).where(PublicIntakeToken.clinic_id == clinic.id))
    assert (access.revoked_at is None) == uncertain
    replay = client.post(path, headers=headers, json=payload)
    assert replay.status_code == 409
    payload["request_id"] = str(uuid4())
    retry = client.post(path, headers=headers, json=payload)
    assert retry.status_code == (409 if uncertain else 502)
    assert len(sends) == (1 if uncertain else 2)
    actions = set(db.scalars(select(AuditEvent.action).where(
        AuditEvent.clinic_id == clinic.id, AuditEvent.action.like("intake.whatsapp_%")
    )))
    assert actions == {"intake.whatsapp_requested",
                       "intake.whatsapp_uncertain" if uncertain else "intake.whatsapp_rejected"}

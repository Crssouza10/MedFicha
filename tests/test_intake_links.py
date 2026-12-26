from datetime import datetime, timedelta, timezone
from types import SimpleNamespace
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app import config
from app.models import Anamnesis, Client, PublicIntakeToken, QuestionnaireVersion
from app.questionnaire import QUESTIONNAIRE_V1
from app.security import hash_token
from tests.helpers import create_member


def setup_intake(db_session: Session, api_client, *, owner_email="owner@example.test"):
    clinic, owner = create_member(db_session, email=owner_email)
    client = Client(clinic_id=clinic.id, full_name="Cliente Sintético")
    questionnaire = QuestionnaireVersion(
        clinic_id=clinic.id,
        version=1,
        title=QUESTIONNAIRE_V1["title"],
        schema_json=QUESTIONNAIRE_V1,
        is_published=True,
    )
    db_session.add_all([client, questionnaire])
    db_session.commit()
    login = api_client.post(
        "/api/v1/auth/login",
        json={"email": owner.email, "password": "correct-horse-battery-staple"},
    )
    return clinic, client, {"Authorization": f"Bearer {login.json()['access_token']}"}


def test_public_intake_token_is_hashed_expires_and_is_consumed(api_client, db_session: Session):
    clinic, client, headers = setup_intake(db_session, api_client)
    created = api_client.post(
        f"/api/v1/clinics/{clinic.id}/intake-links",
        headers=headers,
        json={"client_id": str(client.id), "expires_in_hours": 2},
    )
    assert created.status_code == 201
    payload = created.json()
    raw_token = payload["token"]
    assert payload["url"].split("#")[0] == "https://medficha-git-development-carlos-roberto1.vercel.app/"
    assert payload["url"].endswith("#intake=" + raw_token)
    access = db_session.scalar(
        select(PublicIntakeToken).where(PublicIntakeToken.id == UUID(payload["id"]))
    )
    assert access is not None
    assert access.token_hash == hash_token(raw_token)
    assert access.token_hash != raw_token

    intake_headers = {"Authorization": f"Intake {raw_token}"}
    view = api_client.get("/api/v1/public/intake", headers=intake_headers)
    assert view.status_code == 200
    assert view.json()["questionnaire_version"] == 1
    assert "schema" in view.json()

    saved = api_client.put(
        "/api/v1/public/intake/answers",
        headers=intake_headers,
        json={
            "answers": {
                "nome": "Cliente Sintético",
                "telefone": "+55 11 98888-1401",
                "email": "cliente.sintetico@example.test",
                "cpf": "123.456.789-09",
                "endereco": "Rua Sintética, 50",
                "cep": "01000-000",
                "cidade": "São Paulo",
                "data_nascimento": "1990-01-01",
                "hiv": False,
            }
        },
    )
    assert saved.status_code == 204
    resumed = api_client.get("/api/v1/public/intake", headers=intake_headers)
    assert resumed.status_code == 200
    assert resumed.json()["answers"]["hiv"] is False
    cleared = api_client.put(
        "/api/v1/public/intake/answers",
        headers=intake_headers,
        json={
            "answers": {
                "nome": "Cliente Sintético",
                "telefone": "+55(11)98888-1401",
                "email": "cliente.sintetico@example.test",
                "cpf": "123.456.789-09",
                "endereco": "Rua Sintética, 50",
                "cep": "01000-000",
                "cidade": "São Paulo",
                "data_nascimento": "1990-01-01",
                "hiv": None,
            }
        },
    )
    assert cleared.status_code == 204

    confirmed = api_client.post("/api/v1/public/intake/confirm", headers=intake_headers)
    assert confirmed.status_code == 200
    assert confirmed.json()["status"] == "confirmed"
    assert db_session.query(Anamnesis).one().confirmed_at is not None
    assert client.phone == "+55(11)98888-1401"
    assert client.email == "cliente.sintetico@example.test"
    assert client.address == "Rua Sintética, 50"
    assert client.postal_code == "01000-000"
    assert client.city == "São Paulo"
    assert client.birth_date.isoformat() == "1990-01-01"
    assert client.cpf == "123.456.789-09"
    assert db_session.query(Anamnesis).one().answers_json["hiv"] is None
    assert api_client.get("/api/v1/public/intake", headers=intake_headers).status_code == 404
    assert api_client.post("/api/v1/public/intake/confirm", headers=intake_headers).status_code == 404
    assert (
        api_client.put(
            "/api/v1/public/intake/answers",
            headers=intake_headers,
            json={"answers": {"nome": "Alteração posterior"}},
        ).status_code
        == 404
    )


def test_public_intake_rejects_unknown_answer_fields(api_client, db_session: Session):
    clinic, client, headers = setup_intake(db_session, api_client)
    created = api_client.post(
        f"/api/v1/clinics/{clinic.id}/intake-links",
        headers=headers,
        json={"client_id": str(client.id)},
    )
    intake_headers = {"Authorization": f"Intake {created.json()['token']}"}
    response = api_client.put(
        "/api/v1/public/intake/answers",
        headers=intake_headers,
        json={"answers": {"unknown_field": "not allowed"}},
    )
    assert response.status_code == 422


def test_expired_link_is_unavailable(api_client, db_session: Session):
    clinic, _client, headers = setup_intake(db_session, api_client)
    created = api_client.post(
        f"/api/v1/clinics/{clinic.id}/intake-links",
        headers=headers,
        json={"client_id": str(_client.id)},
    )
    raw_token = created.json()["token"]
    access = db_session.scalar(
        select(PublicIntakeToken).where(PublicIntakeToken.token_hash == hash_token(raw_token))
    )
    access.expires_at = datetime.now(timezone.utc) - timedelta(minutes=1)
    db_session.commit()
    response = api_client.get(
        "/api/v1/public/intake",
        headers={"Authorization": f"Intake {raw_token}"},
    )
    assert response.status_code == 404


def test_staff_revocation_makes_individual_link_unavailable(api_client, db_session: Session):
    clinic, client, staff_headers = setup_intake(db_session, api_client)
    created = api_client.post(
        f"/api/v1/clinics/{clinic.id}/intake-links",
        headers=staff_headers,
        json={"client_id": str(client.id)},
    )
    payload = created.json()
    revoked = api_client.post(
        f"/api/v1/clinics/{clinic.id}/intake-links/{payload['id']}/revoke",
        headers=staff_headers,
    )
    assert revoked.status_code == 200
    assert revoked.json()["revoked"] is True
    assert (
        api_client.get(
            "/api/v1/public/intake",
            headers={"Authorization": f"Intake {payload['token']}"},
        ).status_code
        == 404
    )


def test_confirmed_intake_fills_only_empty_client_profile_fields(api_client, db_session: Session):
    clinic, client, staff_headers = setup_intake(db_session, api_client)
    client.phone = "+55 11 98888-1501"
    client.address = "Endereço já cadastrado"
    db_session.commit()
    created = api_client.post(
        f"/api/v1/clinics/{clinic.id}/intake-links",
        headers=staff_headers,
        json={"client_id": str(client.id)},
    )
    intake_headers = {"Authorization": f"Intake {created.json()['token']}"}
    answers = {
        "nome": "Outro nome respondido",
        "telefone": "+55 11 98888-1502",
        "cpf": "123.456.789-09",
        "endereco": "Endereço informado no link",
        "email": "novo.email@example.test",
        "cep": "01000000",
        "cidade": "Cidade Sintética",
        "data_nascimento": "1991-01-01",
    }
    assert (
        api_client.put(
            "/api/v1/public/intake/answers",
            headers=intake_headers,
            json={"answers": answers},
        ).status_code
        == 204
    )
    assert api_client.post("/api/v1/public/intake/confirm", headers=intake_headers).status_code == 200
    assert client.full_name == "Cliente Sintético"
    assert client.phone == "+55 11 98888-1501"
    assert client.address == "Endereço já cadastrado"
    assert client.email == "novo.email@example.test"


def test_intake_rejects_wrong_development_project_before_creating_token(api_client, db_session, monkeypatch):
    clinic, client, headers = setup_intake(db_session, api_client)
    monkeypatch.setattr(config, "get_settings", lambda: SimpleNamespace(
        app_env="development", public_app_url="https://outro-projeto.example.test"
    ))
    response = api_client.post(
        f"/api/v1/clinics/{clinic.id}/intake-links",
        headers=headers,
        json={"client_id": str(client.id)},
    )
    assert response.status_code == 503
    assert db_session.scalar(select(PublicIntakeToken.id)) is None
    assert db_session.scalar(select(Anamnesis.id)) is None

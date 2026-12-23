from datetime import datetime, time, timedelta, timezone
from uuid import UUID

import pytest
from fastapi import HTTPException

from app.models import Anamnesis, Appointment, Client, Professional, PublicBookingToken, QuestionnaireVersion, WorkDay
from app.public_rate_limit import PublicRateLimiter
from app.questionnaire import QUESTIONNAIRE_V1, clinic_today
from app.security import hash_token
from tests.helpers import create_member


def next_monday():
    today = datetime.now(timezone.utc).date()
    days_ahead = (0 - today.weekday()) % 7 or 7
    return today + timedelta(days=days_ahead)


def prepare_public_clinic(db_session, email="public-owner@example.test"):
    clinic, owner = create_member(db_session, email=email)
    clinic.public_booking_enabled = True
    professional = Professional(
        clinic_id=clinic.id,
        full_name="Profissional Público Sintético",
        phone="+55 11 90000-9000",
        specialty="Especialidade sintética",
        registration="SINTETICO-OS004",
        is_active=True,
    )
    db_session.add(professional)
    db_session.add(
        QuestionnaireVersion(
            clinic_id=clinic.id,
            version=1,
            title=QUESTIONNAIRE_V1["title"],
            schema_json=QUESTIONNAIRE_V1,
            is_published=True,
        )
    )
    db_session.flush()
    db_session.add(
        WorkDay(
            clinic_id=clinic.id,
            professional_id=professional.id,
            weekday=0,
            work_start=time(8),
            work_end=time(17),
            break_start=time(12),
            break_end=time(13),
        )
    )
    db_session.commit()
    return clinic, owner, professional


def synthetic_cpf(seed):
    digits = "".join(character for character in str(seed) if character.isdigit())[-9:].rjust(9, "0")
    if len(set(digits)) == 1:
        digits = "123456789"
    numbers = [int(character) for character in digits]
    first = (sum(number * weight for number, weight in zip(numbers, range(10, 1, -1), strict=True)) * 10) % 11
    first = 0 if first == 10 else first
    numbers.append(first)
    second = (sum(number * weight for number, weight in zip(numbers, range(11, 1, -1), strict=True)) * 10) % 11
    second = 0 if second == 10 else second
    result = digits + str(first) + str(second)
    return f"{result[:3]}.{result[3:6]}.{result[6:9]}-{result[9:]}"


def register_client(api_client, clinic_id, *, name, phone, cpf=None):
    digits = "".join(character for character in phone if character.isdigit())
    answers = {
        "nome": name,
        "telefone": phone,
        "endereco": "Rua Sintética, 100",
        "email": f"cliente{digits[-4:]}@example.test",
        "cpf": cpf or synthetic_cpf(phone),
        "cep": "01000000",
        "cidade": "Cidade Sintética",
        "data_nascimento": "1990-01-01",
    }
    response = api_client.post(
        f"/api/v1/public/clinics/{clinic_id}/client-registration",
        json={"answers": answers},
    )
    assert response.status_code == 201
    assert set(response.json()) == {"token", "expires_at"}
    return response.json()["token"]


def test_public_clinic_listing_is_opt_in_and_professionals_expose_minimum(
    api_client, db_session
):
    private_clinic, _, _ = prepare_public_clinic(
        db_session, email="private-public-owner@example.test"
    )
    private_clinic.public_booking_enabled = False
    public_clinic, _, professional = prepare_public_clinic(
        db_session, email="listed-public-owner@example.test"
    )
    db_session.commit()

    clinics = api_client.get("/api/v1/public/clinics")
    assert clinics.status_code == 200
    assert [item["id"] for item in clinics.json()] == [str(public_clinic.id)]

    questionnaire = api_client.get(
        f"/api/v1/public/clinics/{public_clinic.id}/questionnaire"
    )
    assert questionnaire.status_code == 200
    assert questionnaire.json()["questionnaire_version"] == 1
    assert questionnaire.json()["clinic_date"] == clinic_today(public_clinic.timezone_name).isoformat()
    assert len(
        [
            question
            for section in questionnaire.json()["schema"]["sections"]
            for question in section["questions"]
        ]
    ) == 50

    professionals = api_client.get(
        f"/api/v1/public/clinics/{public_clinic.id}/professionals"
    )
    assert professionals.status_code == 200
    body = professionals.json()
    assert [item["id"] for item in body] == [str(professional.id)]
    assert body[0]["full_name"] == professional.full_name
    assert "phone" not in body[0]
    assert "registration" not in body[0]
    assert len(body[0]["work_days"]) == 1


def test_public_booking_token_is_clinic_scoped_single_use_and_conflict_safe(
    api_client, db_session
):
    clinic, _, professional = prepare_public_clinic(
        db_session, email="booking-public-owner@example.test"
    )
    other_clinic, _, other_professional = prepare_public_clinic(
        db_session, email="other-booking-owner@example.test"
    )
    appointment_day = next_monday()
    token = register_client(
        api_client,
        clinic.id,
        name="Cliente Público Sintético A",
        phone="+55 11 98888-1001",
    )
    client = db_session.query(Client).filter_by(
        clinic_id=clinic.id, full_name="Cliente Público Sintético A"
    ).one()
    anamnesis = db_session.query(Anamnesis).filter_by(client_id=client.id).one()
    assert anamnesis.status == "confirmed"
    assert anamnesis.answers_json["nome"] == client.full_name
    assert anamnesis.questionnaire_version_id is not None
    stored = db_session.query(PublicBookingToken).filter_by(client_id=client.id).one()
    assert stored.token_hash == hash_token(token)
    assert token not in stored.token_hash
    headers = {"Authorization": f"Booking {token}"}

    cross_clinic = api_client.get(
        f"/api/v1/public/clinics/{other_clinic.id}/availability",
        params={
            "professional_id": str(other_professional.id),
            "appointment_date": appointment_day.isoformat(),
        },
        headers=headers,
    )
    assert cross_clinic.status_code == 404

    availability = api_client.get(
        f"/api/v1/public/clinics/{clinic.id}/availability",
        params={
            "professional_id": str(professional.id),
            "appointment_date": appointment_day.isoformat(),
        },
        headers=headers,
    )
    assert availability.status_code == 200
    slots = availability.json()["slots"]
    assert "09:00:00" in slots
    assert "12:00:00" not in slots

    invalid_duration = api_client.post(
        f"/api/v1/public/clinics/{clinic.id}/appointments",
        headers=headers,
        json={
            "professional_id": str(professional.id),
            "appointment_date": appointment_day.isoformat(),
            "start_time": "09:00",
            "duration_minutes": 30,
        },
    )
    assert invalid_duration.status_code == 422

    booking = api_client.post(
        f"/api/v1/public/clinics/{clinic.id}/appointments",
        headers=headers,
        json={
            "professional_id": str(professional.id),
            "appointment_date": appointment_day.isoformat(),
            "start_time": "09:00",
        },
    )
    assert booking.status_code == 201
    assert booking.json()["client_id"] == str(client.id)
    assert booking.json()["status"] == "confirmed"
    appointment = db_session.get(Appointment, UUID(booking.json()["id"]))
    assert appointment is not None
    assert appointment.client_id == client.id
    assert stored.consumed_at is not None

    replay = api_client.post(
        f"/api/v1/public/clinics/{clinic.id}/appointments",
        headers=headers,
        json={
            "professional_id": str(professional.id),
            "appointment_date": appointment_day.isoformat(),
            "start_time": "09:00",
        },
    )
    assert replay.status_code == 404

    second_token = register_client(
        api_client,
        clinic.id,
        name="Cliente Público Sintético B",
        phone="+55 11 98888-1002",
    )
    conflict = api_client.post(
        f"/api/v1/public/clinics/{clinic.id}/appointments",
        headers={"Authorization": f"Booking {second_token}"},
        json={
            "professional_id": str(professional.id),
            "appointment_date": appointment_day.isoformat(),
            "start_time": "09:00",
        },
    )
    assert conflict.status_code == 409


def test_public_registration_rejects_honeypot_and_expired_token(api_client, db_session):
    clinic, _, professional = prepare_public_clinic(
        db_session, email="honeypot-public-owner@example.test"
    )
    response = api_client.post(
        f"/api/v1/public/clinics/{clinic.id}/client-registration",
        json={
            "answers": {"nome": "Bot Sintético", "telefone": "+55 11 98888-1003"},
            "website": "filled-by-automation",
        },
    )
    assert response.status_code == 400
    assert db_session.query(Client).filter_by(clinic_id=clinic.id).count() == 0

    client = Client(clinic_id=clinic.id, full_name="Cliente Expirado Sintético")
    db_session.add(client)
    db_session.flush()
    raw_token = "expired-test-token"
    db_session.add(
        PublicBookingToken(
            clinic_id=clinic.id,
            client_id=client.id,
            token_hash=hash_token(raw_token),
            expires_at=datetime.now(timezone.utc) - timedelta(minutes=1),
        )
    )
    db_session.commit()
    expired = api_client.get(
        f"/api/v1/public/clinics/{clinic.id}/availability",
        params={
            "professional_id": str(professional.id),
            "appointment_date": "2030-01-07",
        },
        headers={"Authorization": f"Booking {raw_token}"},
    )
    assert expired.status_code == 404



def test_full_public_anamnesis_and_client_profile_commit_together(api_client, db_session):
    clinic, _, _ = prepare_public_clinic(
        db_session, email="full-anamnesis-public-owner@example.test"
    )
    answers = {
        "data_ficha": "1900-01-01",
        "nome": "Cliente Anamnese Sintético Completo",
        "endereco": "Rua Sintética, 100",
        "telefone": "+55 11 98888-1201",
        "email": "cliente.sintetico@example.test",
        "cpf": "123.456.789-09",
        "cep": "01000-000",
        "cidade": "São Paulo",
        "data_nascimento": "1990-01-01",
        "trouxe_raio_x": True,
        "febre_reumatica": False,
        "hepatite": False,
        "diabetes": False,
        "pressao_alta": False,
        "pressao_baixa": False,
        "hiv": False,
        "alteracao_coagulacao": False,
        "problemas_cicatrizacao": False,
        "fumante": False,
        "drogas": False,
        "gravidez": False,
        "bebidas_alcoolicas": False,
        "problemas_cardiacos": False,
        "problemas_renais": False,
        "problemas_respiratorios": False,
        "problemas_gastricos": False,
        "tratamento_medico_atual": False,
        "internacao_recente": False,
        "motivo_internacao": "Resposta sintética",
        "usa_medicacao": False,
        "medicacoes": "Nenhuma",
        "alergias": False,
        "alergias_quais": "Nenhuma",
        "problemas_anestesia": False,
        "problemas_hemorragia": False,
        "outras_doencas": False,
        "outras_doencas_quais": "Nenhuma",
        "ultima_visita_dentista": "2025",
        "como_conheceu": "Indicação sintética",
        "medo_dentista": False,
        "tratamento_buscado": "Avaliação sintética",
        "satisfeito_estetica": True,
        "ritmo_musica": "Instrumental",
        "programa_tv": "Documentários",
        "genero_filmes": "Comédia",
        "gosta_esportes": True,
        "esportes_quais": "Natação",
        "time": "Time sintético",
        "instagram": "perfil.sintetico",
        "observacoes": "Somente dados sintéticos",
    }
    response = api_client.post(
        f"/api/v1/public/clinics/{clinic.id}/client-registration",
        json={"answers": answers},
    )
    assert response.status_code == 201

    client = db_session.query(Client).filter_by(clinic_id=clinic.id).one()
    anamnesis = db_session.query(Anamnesis).filter_by(clinic_id=clinic.id).one()
    assert client.full_name == answers["nome"]
    assert client.address == answers["endereco"]
    assert client.phone == "+55(11)98888-1201"
    assert client.email == answers["email"]
    assert client.cpf == "123.456.789-09"
    assert client.postal_code == "01000-000"
    assert client.city == answers["cidade"]
    assert client.birth_date.isoformat() == answers["data_nascimento"]
    assert anamnesis.answers_json["data_ficha"] == clinic_today(clinic.timezone_name).isoformat()
    assert anamnesis.answers_json["telefone"] == client.phone
    assert anamnesis.answers_json["cpf"] == client.cpf
    assert anamnesis.answers_json["cep"] == client.postal_code
    assert anamnesis.client_id == client.id
    assert anamnesis.confirmed_at is not None
    assert db_session.query(PublicBookingToken).filter_by(client_id=client.id).count() == 1


def test_public_anamnesis_rejects_unknown_fields_and_duplicate_cpf(api_client, db_session):
    clinic, _, _ = prepare_public_clinic(
        db_session, email="duplicate-anamnesis-public-owner@example.test"
    )
    unknown = api_client.post(
        f"/api/v1/public/clinics/{clinic.id}/client-registration",
        json={
            "answers": {
                "nome": "Cliente Desconhecido Sintético",
                "telefone": "+55 11 98888-1301",
                "campo_desconhecido": "bloqueado",
            }
        },
    )
    assert unknown.status_code == 422
    assert db_session.query(Client).filter_by(clinic_id=clinic.id).count() == 0

    register_client(
        api_client,
        clinic.id,
        name="Cliente CPF Sintético",
        phone="+55 11 98888-1302",
        cpf="123.456.789-09",
    )
    duplicate = api_client.post(
        f"/api/v1/public/clinics/{clinic.id}/client-registration",
        json={
            "answers": {
                "nome": "Outro Nome Sintético",
                "telefone": "+55 11 98888-1303",
                "cpf": "12345678909",
                "endereco": "Rua Sintética, 200",
                "email": "outro.sintetico@example.test",
                "cep": "01000000",
                "cidade": "Cidade Sintética",
                "data_nascimento": "1991-01-01",
            }
        },
    )
    assert duplicate.status_code == 409
    assert db_session.query(Client).filter_by(clinic_id=clinic.id).count() == 1

def test_public_rate_limiter_returns_retry_after():
    limiter = PublicRateLimiter()
    limiter.check_key("test", "synthetic-subject", limit=1, window_seconds=60)
    with pytest.raises(HTTPException) as error:
        limiter.check_key("test", "synthetic-subject", limit=1, window_seconds=60)
    assert error.value.status_code == 429
    assert error.value.headers["Retry-After"]



def test_public_registration_rejects_a_clinic_that_has_not_opted_in(api_client, db_session):
    clinic, _, _ = prepare_public_clinic(
        db_session, email="disabled-public-owner@example.test"
    )
    clinic.public_booking_enabled = False
    db_session.commit()

    response = api_client.post(
        f"/api/v1/public/clinics/{clinic.id}/client-registration",
        json={
            "answers": {
                "nome": "Cliente Bloqueado Sintético",
                "telefone": "+55 11 98888-1004",
            },
        },
    )
    assert response.status_code == 404
    assert db_session.query(Client).filter_by(clinic_id=clinic.id).count() == 0

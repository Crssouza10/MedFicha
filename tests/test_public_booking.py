from datetime import datetime, time, timedelta, timezone
from uuid import UUID

import pytest
from fastapi import HTTPException

from app.models import Appointment, Client, Professional, PublicBookingToken, WorkDay
from app.public_rate_limit import PublicRateLimiter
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


def register_client(api_client, clinic_id, *, name, phone):
    response = api_client.post(
        f"/api/v1/public/clinics/{clinic_id}/client-registration",
        json={
            "full_name": name,
            "phone": phone,
            "birth_date": "1990-01-01",
            "gender": "Não informado",
        },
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
            "full_name": "Bot Sintético",
            "phone": "+55 11 98888-1003",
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
            "full_name": "Cliente Bloqueado Sintético",
            "phone": "+55 11 98888-1004",
        },
    )
    assert response.status_code == 404
    assert db_session.query(Client).filter_by(clinic_id=clinic.id).count() == 0

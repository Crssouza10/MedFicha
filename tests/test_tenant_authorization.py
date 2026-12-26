from app.models import Client
from tests.helpers import create_member


def test_client_list_is_scoped_to_member_clinic(api_client, db_session):
    clinic_one, owner = create_member(db_session, email="owner@example.test")
    clinic_two, _other_owner = create_member(db_session, email="other@example.test")
    db_session.add_all(
        [
            Client(clinic_id=clinic_one.id, full_name="Cliente Sintético A"),
            Client(clinic_id=clinic_two.id, full_name="Cliente Sintético B"),
        ]
    )
    db_session.commit()

    token = api_client.post(
        "/api/v1/auth/login",
        json={"email": owner.email, "password": "correct-horse-battery-staple"},
    ).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}

    response = api_client.get(f"/api/v1/clinics/{clinic_one.id}/clients", headers=headers)
    assert response.status_code == 200
    assert [client["full_name"] for client in response.json()] == ["Cliente Sintético A"]

    outside_response = api_client.get(
        f"/api/v1/clinics/{clinic_two.id}/clients", headers=headers
    )
    assert outside_response.status_code == 404


def test_clinic_route_requires_authentication(api_client, db_session):
    clinic, _user = create_member(db_session)
    response = api_client.get(f"/api/v1/clinics/{clinic.id}/clients")
    assert response.status_code == 401


def test_professional_role_cannot_list_all_clients(api_client, db_session):
    clinic, professional = create_member(
        db_session,
        role="professional",
        email="professional@example.test",
    )
    token = api_client.post(
        "/api/v1/auth/login",
        json={
            "email": professional.email,
            "password": "correct-horse-battery-staple",
        },
    ).json()["access_token"]
    response = api_client.get(
        f"/api/v1/clinics/{clinic.id}/clients",
        headers={"Authorization": f"Bearer {token}"},
    )
    assert response.status_code == 403


def test_database_rejects_cross_clinic_appointment_relationships(api_client, db_session):
    import uuid
    from datetime import datetime, timezone

    import pytest
    from sqlalchemy.exc import IntegrityError

    from app.models import Appointment, Professional

    clinic_one, _owner_one = create_member(db_session, email="one@example.test")
    clinic_two, _owner_two = create_member(db_session, email="two@example.test")
    client_one = Client(clinic_id=clinic_one.id, full_name="Cliente Sintético")
    professional_two = Professional(
        clinic_id=clinic_two.id,
        full_name="Profissional Sintético",
    )
    db_session.add_all([client_one, professional_two])
    db_session.commit()

    appointment = Appointment(
        id=uuid.uuid4(),
        clinic_id=clinic_one.id,
        client_id=client_one.id,
        professional_id=professional_two.id,
        appointment_type="avaliacao",
        starts_at=datetime(2030, 1, 2, 10, 0, tzinfo=timezone.utc),
        ends_at=datetime(2030, 1, 2, 11, 0, tzinfo=timezone.utc),
        status="pending",
    )
    db_session.add(appointment)
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()


def test_professional_user_must_belong_to_same_clinic(db_session):
    import pytest
    from sqlalchemy.exc import IntegrityError

    from app.models import Professional

    clinic_one, user_one = create_member(db_session, email="one-professional@example.test")
    clinic_two, _user_two = create_member(db_session, email="two-professional@example.test")
    db_session.add(
        Professional(
            clinic_id=clinic_two.id,
            user_id=user_one.id,
            full_name="Profissional Sintético",
        )
    )
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()
    assert clinic_one.id != clinic_two.id


def test_client_search_matches_name_cpf_or_phone_inside_clinic(api_client, db_session):
    clinic, owner = create_member(db_session, email="search-owner@example.test")
    db_session.add_all(
        [
            Client(
                clinic_id=clinic.id,
                full_name="Cliente Busca Sintético",
                phone="+55 11 98888-1601",
                cpf="12345678900",
            ),
            Client(
                clinic_id=clinic.id,
                full_name="Outro Cliente Sintético",
                phone="+55 11 98888-1602",
            ),
        ]
    )
    db_session.commit()
    token = api_client.post(
        "/api/v1/auth/login",
        json={"email": owner.email, "password": "correct-horse-battery-staple"},
    ).json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    for query in ("Busca", "12345678900", "98888-1601"):
        response = api_client.get(
            f"/api/v1/clinics/{clinic.id}/clients",
            params={"search": query},
            headers=headers,
        )
        assert response.status_code == 200
        assert [item["full_name"] for item in response.json()] == ["Cliente Busca Sintético"]


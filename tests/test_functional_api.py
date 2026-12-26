from datetime import time
from uuid import UUID

from app.models import Anamnesis, Client, ClinicMembership, Professional, QuestionnaireVersion, WorkDay
from app.questionnaire import QUESTIONNAIRE_V1
from tests.helpers import create_member


def auth_headers(api_client, user):
    result = api_client.post(
        "/api/v1/auth/login",
        json={"email": user.email, "password": "correct-horse-battery-staple"},
    )
    assert result.status_code == 200
    return {"Authorization": f"Bearer {result.json()['access_token']}"}


def schedule(weekday=0, start="08:00", end="17:00"):
    return {
        "weekday": weekday,
        "work_start": start,
        "work_end": end,
        "break_start": "12:00",
        "break_end": "13:00",
    }


def complete_client_payload(**overrides):
    payload = {
        "full_name": "Cliente Sintético de Teste",
        "phone": "+55(11)98888-1111",
        "email": "cliente.sintetico@example.test",
        "address": "Rua Sintética, 100",
        "postal_code": "01000-000",
        "city": "Cidade Sintética",
        "cpf": "123.456.789-09",
        "birth_date": "1990-03-14",
        "gender": None,
    }
    payload.update(overrides)
    return payload


def test_memberships_and_client_crud_are_tenant_scoped(api_client, db_session):
    clinic, owner = create_member(db_session, email="client-owner@example.test")
    other_clinic, _ = create_member(db_session, email="other-owner@example.test")
    db_session.add(ClinicMembership(clinic_id=other_clinic.id, user_id=owner.id, role="admin"))
    db_session.commit()
    headers = auth_headers(api_client, owner)

    memberships = api_client.get("/api/v1/auth/memberships", headers=headers)
    assert memberships.status_code == 200
    assert {item["clinic_id"] for item in memberships.json()} == {str(clinic.id), str(other_clinic.id)}

    created = api_client.post(
        f"/api/v1/clinics/{clinic.id}/clients",
        headers=headers,
        json=complete_client_payload(full_name="Cliente de teste", gender="Não informado"),
    )
    assert created.status_code == 201
    client_id = created.json()["id"]
    assert created.json()["gender"] == "Não informado"
    assert api_client.put(
        f"/api/v1/clinics/{other_clinic.id}/clients/{client_id}",
        headers=headers,
        json=complete_client_payload(full_name="Acesso fora do tenant"),
    ).status_code == 404

    updated = api_client.put(
        f"/api/v1/clinics/{clinic.id}/clients/{client_id}",
        headers=headers,
        json=complete_client_payload(full_name="Cliente atualizado"),
    )
    assert updated.status_code == 200
    assert updated.json()["full_name"] == "Cliente atualizado"
    assert api_client.delete(f"/api/v1/clinics/{clinic.id}/clients/{client_id}", headers=headers).status_code == 204
    assert api_client.get(f"/api/v1/clinics/{clinic.id}/clients", headers=headers).json() == []
    archived = api_client.get(
        f"/api/v1/clinics/{clinic.id}/clients?include_inactive=true", headers=headers
    )
    assert archived.json()[0]["is_active"] is False


def test_client_contact_formats_are_normalized_and_searchable(api_client, db_session):
    clinic, owner = create_member(db_session, email="formatted-client-owner@example.test")
    headers = auth_headers(api_client, owner)
    created = api_client.post(
        f"/api/v1/clinics/{clinic.id}/clients",
        headers=headers,
        json={
            "full_name": "Cliente Formato Sintético",
            "phone": "+55 11 98888-1111",
            "email": " Cliente.Sintetico@EXAMPLE.TEST ",
            "cpf": "12345678909",
            "postal_code": "01000000",
            "address": "Rua Sintética, 100",
            "city": "Cidade Sintética",
            "birth_date": "1990-03-14",
        },
    )
    assert created.status_code == 201
    assert created.json()["phone"] == "+55(11)98888-1111"
    assert created.json()["email"] == "cliente.sintetico@example.test"
    assert created.json()["cpf"] == "123.456.789-09"
    assert created.json()["postal_code"] == "01000-000"
    by_phone = api_client.get(
        f"/api/v1/clinics/{clinic.id}/clients?search=988881111", headers=headers
    )
    by_cpf = api_client.get(
        f"/api/v1/clinics/{clinic.id}/clients?search=12345678909", headers=headers
    )
    assert [row["id"] for row in by_phone.json()] == [created.json()["id"]]
    assert [row["id"] for row in by_cpf.json()] == [created.json()["id"]]
    invalid = api_client.post(
        f"/api/v1/clinics/{clinic.id}/clients",
        headers=headers,
        json=complete_client_payload(full_name="Contato inválido", phone="119999"),
    )
    assert invalid.status_code == 422


def test_client_api_requires_personal_profile_on_create_and_update(api_client, db_session):
    clinic, owner = create_member(db_session, email="required-client-owner@example.test")
    headers = auth_headers(api_client, owner)
    path = f"/api/v1/clinics/{clinic.id}/clients"

    missing_create = api_client.post(path, headers=headers, json={"full_name": "Cliente Sintético Incompleto"})
    assert missing_create.status_code == 422
    missing_fields = {tuple(item["loc"][-1:]) for item in missing_create.json()["detail"]}
    assert missing_fields >= {("phone",), ("email",), ("address",), ("postal_code",), ("city",), ("cpf",), ("birth_date",)}

    created = api_client.post(path, headers=headers, json=complete_client_payload(full_name="Cliente Sintético Atualizável"))
    assert created.status_code == 201
    client_id = created.json()["id"]

    missing_update = api_client.put(
        f"{path}/{client_id}", headers=headers, json={"full_name": "Cliente Sintético Atualizável"}
    )
    assert missing_update.status_code == 422

    blank_update = api_client.put(
        f"{path}/{client_id}", headers=headers, json=complete_client_payload(phone="  ")
    )
    assert blank_update.status_code == 422
    assert any(item["loc"][-1] == "phone" for item in blank_update.json()["detail"])

    unchanged = api_client.get(f"{path}?search=Atualizável", headers=headers).json()[0]
    assert unchanged["phone"] == "+55(11)98888-1111"
    assert unchanged["profile_complete"] is True
    assert unchanged["missing_required_fields"] == []


def test_legacy_incomplete_client_is_flagged_without_changing_its_values(api_client, db_session):
    clinic, owner = create_member(db_session, email="legacy-client-owner@example.test")
    headers = auth_headers(api_client, owner)
    legacy = Client(clinic_id=clinic.id, full_name="Cliente Sintético Legado")
    db_session.add(legacy)
    db_session.commit()

    response = api_client.get(
        f"/api/v1/clinics/{clinic.id}/clients?search=Legado", headers=headers
    )
    assert response.status_code == 200
    assert len(response.json()) == 1
    profile = response.json()[0]
    assert profile["profile_complete"] is False
    assert set(profile["missing_required_fields"]) == {
        "phone", "email", "address", "postal_code", "city", "cpf", "birth_date"
    }
    assert legacy.phone is None and legacy.email is None


def test_professional_schedule_and_role_permissions(api_client, db_session):
    clinic, owner = create_member(db_session, email="professional-owner@example.test")
    headers = auth_headers(api_client, owner)
    created = api_client.post(
        f"/api/v1/clinics/{clinic.id}/professionals",
        headers=headers,
        json={"full_name": "Profissional de teste", "work_days": [schedule()]},
    )
    assert created.status_code == 201
    professional_id = created.json()["id"]
    assert created.json()["work_days"][0]["weekday"] == 0

    replaced = api_client.put(
        f"/api/v1/clinics/{clinic.id}/professionals/{professional_id}/work-days",
        headers=headers,
        json=[schedule(weekday=1, start="09:00", end="18:00")],
    )
    assert replaced.status_code == 200
    assert replaced.json()[0]["weekday"] == 1
    model = db_session.get(Professional, UUID(professional_id))
    assert model is not None
    assert db_session.query(WorkDay).filter_by(professional_id=model.id).one().weekday == 1

    _, attendant = create_member(db_session, role="attendant", email="attendant-test@example.test")
    db_session.add(ClinicMembership(clinic_id=clinic.id, user_id=attendant.id, role="attendant"))
    db_session.commit()
    attendant_created = api_client.post(
        f"/api/v1/clinics/{clinic.id}/professionals",
        headers=auth_headers(api_client, attendant),
        json={"full_name": "Profissional sintético cadastrado pelo Atendente"},
    )
    assert attendant_created.status_code == 201


def test_professional_cannot_read_another_professionals_work_days(api_client, db_session):
    clinic, user = create_member(db_session, role="professional", email="linked-professional@example.test")
    _, owner = create_member(db_session, email="schedule-owner@example.test")
    db_session.add(ClinicMembership(clinic_id=clinic.id, user_id=owner.id, role="admin"))
    own_profile = Professional(clinic_id=clinic.id, user_id=user.id, full_name="Perfil vinculado")
    other_profile = Professional(clinic_id=clinic.id, full_name="Outro perfil")
    db_session.add_all([own_profile, other_profile])
    db_session.flush()
    db_session.add_all([
        WorkDay(clinic_id=clinic.id, professional_id=own_profile.id, weekday=0, work_start=time(8), work_end=time(12)),
        WorkDay(clinic_id=clinic.id, professional_id=other_profile.id, weekday=1, work_start=time(9), work_end=time(13)),
    ])
    db_session.commit()
    headers = auth_headers(api_client, user)

    own = api_client.get(
        f"/api/v1/clinics/{clinic.id}/professionals/{own_profile.id}/work-days", headers=headers
    )
    other = api_client.get(
        f"/api/v1/clinics/{clinic.id}/professionals/{other_profile.id}/work-days", headers=headers
    )
    assert own.status_code == 200
    assert len(own.json()) == 1
    assert other.status_code == 403


def test_appointments_apply_hours_breaks_and_conflict_guards(api_client, db_session):
    clinic, owner = create_member(db_session, email="appointment-owner@example.test")
    headers = auth_headers(api_client, owner)
    client_a = Client(clinic_id=clinic.id, full_name="Cliente A")
    client_b = Client(clinic_id=clinic.id, full_name="Cliente B")
    professional_a = Professional(clinic_id=clinic.id, full_name="Profissional A")
    professional_b = Professional(clinic_id=clinic.id, full_name="Profissional B")
    db_session.add_all([client_a, client_b, professional_a, professional_b])
    db_session.flush()
    for professional in (professional_a, professional_b):
        db_session.add(WorkDay(
            clinic_id=clinic.id,
            professional_id=professional.id,
            weekday=0,
            work_start=time(8),
            work_end=time(17),
            break_start=time(12),
            break_end=time(13),
        ))
    db_session.commit()
    base = {
        "client_id": str(client_a.id),
        "professional_id": str(professional_a.id),
        "appointment_type": "Avaliação",
        "appointment_date": "2030-01-07",
        "start_time": "09:00",
        "duration_minutes": 60,
    }
    created = api_client.post(f"/api/v1/clinics/{clinic.id}/appointments", headers=headers, json=base)
    assert created.status_code == 201
    appointment_id = created.json()["id"]
    prof_conflict = api_client.post(
        f"/api/v1/clinics/{clinic.id}/appointments", headers=headers,
        json={**base, "client_id": str(client_b.id), "start_time": "09:30"},
    )
    assert prof_conflict.status_code == 409
    client_conflict = api_client.post(
        f"/api/v1/clinics/{clinic.id}/appointments", headers=headers,
        json={**base, "professional_id": str(professional_b.id)},
    )
    assert client_conflict.status_code == 409
    break_conflict = api_client.post(
        f"/api/v1/clinics/{clinic.id}/appointments", headers=headers,
        json={**base, "client_id": str(client_b.id), "professional_id": str(professional_b.id), "start_time": "12:00"},
    )
    assert break_conflict.status_code == 422
    cancelled = api_client.post(
        f"/api/v1/clinics/{clinic.id}/appointments/{appointment_id}/cancel", headers=headers
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"
    reused = api_client.post(
        f"/api/v1/clinics/{clinic.id}/appointments", headers=headers,
        json={**base, "client_id": str(client_b.id)},
    )
    assert reused.status_code == 201


def test_attendant_can_list_anamnesis_status_and_read_authorized_answers(api_client, db_session):
    clinic, owner = create_member(db_session, email="anamnesis-owner@example.test")
    client = Client(clinic_id=clinic.id, full_name="Cliente ficha teste")
    questionnaire = QuestionnaireVersion(
        clinic_id=clinic.id,
        version=1,
        title=QUESTIONNAIRE_V1["title"],
        schema_json=QUESTIONNAIRE_V1,
        is_published=True,
    )
    db_session.add_all([client, questionnaire])
    db_session.flush()
    item = Anamnesis(
        clinic_id=clinic.id,
        client_id=client.id,
        questionnaire_version_id=questionnaire.id,
        created_by_user_id=owner.id,
        status="confirmed",
        answers_json={"hiv": False},
    )
    db_session.add(item)
    _, attendant = create_member(db_session, role="attendant", email="ficha-attendant@example.test")
    db_session.add(ClinicMembership(clinic_id=clinic.id, user_id=attendant.id, role="attendant"))
    db_session.commit()
    headers = auth_headers(api_client, attendant)
    summary = api_client.get(f"/api/v1/clinics/{clinic.id}/anamneses", headers=headers)
    assert summary.status_code == 200
    assert summary.json()[0]["status"] == "confirmed"
    detail = api_client.get(f"/api/v1/clinics/{clinic.id}/anamneses/{item.id}", headers=headers)
    assert detail.status_code == 200
    assert detail.json()["answers"]["hiv"] is False


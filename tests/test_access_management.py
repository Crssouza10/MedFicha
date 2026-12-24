from datetime import timedelta, timezone
from uuid import UUID

from app import functional_api
from app.models import (
    Anamnesis,
    AuthSession,
    Client,
    ClientAccount,
    ClinicMembership,
    QuestionnaireVersion,
    User,
    utc_now,
)
from app.security import hash_password, verify_password
from tests.helpers import create_member


def login(api_client, email, password):
    result = api_client.post(
        "/api/v1/auth/login", json={"email": email, "password": password}
    )
    assert result.status_code == 200
    return result.json()


def client_payload(email="new-client@example.test"):
    return {
        "full_name": "Cliente Sintético",
        "phone": "+55(11)98888-1111",
        "email": email,
        "address": "Rua Sintética, 100",
        "postal_code": "01000-000",
        "city": "Cidade Sintética",
        "cpf": "123.456.789-09",
        "birth_date": "1990-03-14",
    }


def test_client_creation_provisions_verified_self_service_account(api_client, db_session, monkeypatch):
    clinic, owner = create_member(db_session, email="account-owner@example.test")
    owner_login = login(api_client, owner.email, "correct-horse-battery-staple")
    headers = {"Authorization": f"Bearer {owner_login['access_token']}"}
    sent = []

    def deliver(email, password, *, account_type):
        sent.append((email, password, account_type))
        return True

    monkeypatch.setattr(functional_api, "send_temporary_access_email", deliver)
    response = api_client.post(
        f"/api/v1/clinics/{clinic.id}/clients", headers=headers, json=client_payload()
    )

    assert response.status_code == 201
    assert response.json()["account_delivery_status"] == "sent"
    assert len(sent) == 1
    email, temporary_password, account_type = sent[0]
    assert email == "new-client@example.test"
    assert len(temporary_password) == 12 and temporary_password.isdigit()
    assert account_type == "individual de cliente"

    account = db_session.query(ClientAccount).one()
    user = db_session.get(User, account.user_id)
    assert user is not None and user.must_change_password is True
    assert user.password_hash != temporary_password
    assert verify_password(temporary_password, user.password_hash)
    assert user.temporary_password_expires_at is not None
    expiry = user.temporary_password_expires_at
    if expiry.tzinfo is None:
        expiry = expiry.replace(tzinfo=timezone.utc)
    assert timedelta(hours=23, minutes=59) <= expiry - utc_now() <= timedelta(hours=24, minutes=1)
    assert account.email_verified_at is None

    first_login = login(api_client, user.email, temporary_password)
    assert first_login["must_change_password"] is True
    account = db_session.query(ClientAccount).one()
    assert account.email_verified_at is not None
    first_headers = {"Authorization": f"Bearer {first_login['access_token']}"}
    assert api_client.get(
        f"/api/v1/clinics/{clinic.id}/client-portal/profile", headers=first_headers
    ).status_code == 403
    changed = api_client.post(
        "/api/v1/auth/password/change",
        headers=first_headers,
        json={"current_password": temporary_password, "new_password": "client-new-password-2026"},
    )
    assert changed.status_code == 200
    assert api_client.get("/api/v1/auth/me", headers=first_headers).status_code == 401

    client_login = login(api_client, user.email, "client-new-password-2026")
    client_headers = {"Authorization": f"Bearer {client_login['access_token']}"}
    profile = api_client.get(
        f"/api/v1/clinics/{clinic.id}/client-portal/profile", headers=client_headers
    )
    assert profile.status_code == 200
    assert profile.json()["email"] == user.email

    other_client = Client(
        clinic_id=clinic.id,
        full_name="Outra Cliente Sintética",
        email="other-client@example.test",
    )
    other_user = User(
        email="other-client@example.test",
        full_name="Outra Cliente Sintética",
        password_hash=hash_password("other-client-password-2026"),
    )
    questionnaire = QuestionnaireVersion(
        clinic_id=clinic.id,
        version=1,
        title="Questionário sintético",
        schema_json={"version": 1, "sections": []},
    )
    db_session.add_all([other_client, other_user, questionnaire])
    db_session.flush()
    other_account = ClientAccount(
        clinic_id=clinic.id,
        client_id=other_client.id,
        user_id=other_user.id,
        credential_delivery_status="pending",
    )
    other_form = Anamnesis(
        clinic_id=clinic.id,
        client_id=other_client.id,
        questionnaire_version_id=questionnaire.id,
        status="confirmed",
        answers_json={"motivo": "sintético"},
        confirmed_at=utc_now(),
    )
    db_session.add_all([other_account, other_form])
    db_session.commit()
    denied = api_client.get(
        f"/api/v1/clinics/{clinic.id}/client-portal/anamneses/{other_form.id}",
        headers=client_headers,
    )
    assert denied.status_code == 404


def test_existing_email_cannot_be_linked_without_owner_confirmation(api_client, db_session):
    clinic, owner = create_member(db_session, email="collision-owner@example.test")
    owner_login = login(api_client, owner.email, "correct-horse-battery-staple")
    headers = {"Authorization": f"Bearer {owner_login['access_token']}"}
    existing = User(
        email="existing-account@example.test",
        full_name="Conta Existente Sintética",
        password_hash=hash_password("existing-account-password-2026"),
    )
    db_session.add(existing)
    db_session.commit()

    response = api_client.post(
        f"/api/v1/clinics/{clinic.id}/clients",
        headers=headers,
        json=client_payload(email=existing.email),
    )
    assert response.status_code == 409
    assert db_session.query(Client).filter_by(email=existing.email).count() == 0
    assert db_session.query(ClientAccount).count() == 0


def test_attendant_save_of_existing_client_provisions_account_after_commit(
    api_client, db_session, monkeypatch
):
    clinic, owner = create_member(db_session, email="legacy-account-owner@example.test")
    owner_login = login(api_client, owner.email, "correct-horse-battery-staple")
    headers = {"Authorization": f"Bearer {owner_login['access_token']}"}
    client = Client(clinic_id=clinic.id, full_name="Cliente Público Sintético")
    db_session.add(client)
    db_session.commit()
    delivered = []

    def deliver(email, password, *, account_type):
        assert db_session.query(ClientAccount).count() == 1
        delivered.append((email, password, account_type))
        return False

    monkeypatch.setattr(functional_api, "send_temporary_access_email", deliver)
    response = api_client.put(
        f"/api/v1/clinics/{clinic.id}/clients/{client.id}",
        headers=headers,
        json=client_payload(email="public-client@example.test"),
    )

    assert response.status_code == 200
    assert response.json()["account_delivery_status"] == "failed"
    assert delivered and delivered[0][0] == "public-client@example.test"
    user = db_session.query(User).filter_by(email="public-client@example.test").one()
    account = db_session.query(ClientAccount).filter_by(client_id=client.id).one()
    assert account.user_id == user.id
    assert user.must_change_password is True


def test_existing_identity_is_not_automatically_linked_to_legacy_client(api_client, db_session):
    clinic, owner = create_member(db_session, email="existing-link-owner@example.test")
    owner_login = login(api_client, owner.email, "correct-horse-battery-staple")
    headers = {"Authorization": f"Bearer {owner_login['access_token']}"}
    existing_client = Client(clinic_id=clinic.id, full_name="Cliente legado sintético")
    existing_user = User(
        email="existing-person@example.test",
        full_name="Conta de pessoa sintética",
        password_hash=hash_password("existing-person-password-2026"),
    )
    db_session.add_all([existing_client, existing_user])
    db_session.commit()

    response = api_client.put(
        f"/api/v1/clinics/{clinic.id}/clients/{existing_client.id}",
        headers=headers,
        json=client_payload(email=existing_user.email),
    )

    assert response.status_code == 200
    assert response.json()["account_link_status"] == "confirmation_required"
    assert db_session.query(ClientAccount).count() == 0


def test_collaborator_management_role_boundaries_last_master_and_session_revocation(
    api_client, db_session, monkeypatch
):
    clinic, owner = create_member(db_session, email="master-owner@example.test")
    owner_login = login(api_client, owner.email, "correct-horse-battery-staple")
    owner_headers = {"Authorization": f"Bearer {owner_login['access_token']}"}
    admin = User(
        email="master-admin@example.test",
        full_name="Master Admin Sintético",
        password_hash=hash_password("correct-horse-battery-staple"),
    )
    db_session.add(admin)
    db_session.flush()
    db_session.add(ClinicMembership(clinic_id=clinic.id, user_id=admin.id, role="admin"))
    db_session.commit()
    admin_login = login(api_client, admin.email, "correct-horse-battery-staple")
    admin_headers = {"Authorization": f"Bearer {admin_login['access_token']}"}
    base = f"/api/v1/clinics/{clinic.id}/collaborators"

    forbidden = api_client.post(
        base,
        headers=admin_headers,
        json={"full_name": "Novo Master Sintético", "email": "new-master@example.test", "role": "owner"},
    )
    assert forbidden.status_code == 403

    sent = []
    monkeypatch.setattr(
        "app.access_api.send_temporary_access_email",
        lambda email, password, *, account_type: sent.append((email, password, account_type)) or True,
    )
    created = api_client.post(
        base,
        headers=owner_headers,
        json={"full_name": "Atendente Sintético", "email": "new-attendant@example.test", "role": "attendant"},
    )
    assert created.status_code == 201
    assert created.json()["credential_delivery_status"] == "sent"
    attendant_login = login(api_client, sent[0][0], sent[0][1])
    attendant_headers = {"Authorization": f"Bearer {attendant_login['access_token']}"}
    collaborator_id = UUID(created.json()["user_id"])

    blocked_list = api_client.get(base, headers=attendant_headers)
    assert blocked_list.status_code == 403
    deactivated = api_client.post(
        f"{base}/{collaborator_id}/deactivate", headers=owner_headers
    )
    assert deactivated.status_code == 200 and deactivated.json()["is_active"] is False
    db_session.expire_all()
    attendant_session = db_session.query(AuthSession).filter_by(user_id=collaborator_id).one()
    assert attendant_session.revoked_at is not None
    reactivated = api_client.post(
        f"{base}/{collaborator_id}/reactivate", headers=owner_headers
    )
    assert reactivated.status_code == 200 and reactivated.json()["is_active"] is True
    last_master = api_client.post(
        f"{base}/{owner.id}/deactivate", headers=owner_headers
    )
    assert last_master.status_code == 200


def test_last_master_cannot_be_deactivated(api_client, db_session):
    clinic, owner = create_member(db_session, email="last-master@example.test")
    owner_login = login(api_client, owner.email, "correct-horse-battery-staple")
    owner_headers = {"Authorization": f"Bearer {owner_login['access_token']}"}
    response = api_client.post(
        f"/api/v1/clinics/{clinic.id}/collaborators/{owner.id}/deactivate",
        headers=owner_headers,
    )
    assert response.status_code == 409


def test_client_account_reads_are_scoped_to_authenticated_user(api_client, db_session):
    clinic, owner = create_member(db_session, email="portal-owner@example.test")
    owner_login = login(api_client, owner.email, "correct-horse-battery-staple")
    headers = {"Authorization": f"Bearer {owner_login['access_token']}"}
    client = Client(
        clinic_id=clinic.id,
        full_name="Cliente Portal Sintético",
        email="portal-client@example.test",
    )
    user = User(
        email=client.email,
        full_name=client.full_name,
        password_hash=hash_password("portal-client-password-2026"),
    )
    db_session.add_all([client, user])
    db_session.flush()
    db_session.add(
        ClientAccount(
            clinic_id=clinic.id,
            client_id=client.id,
            user_id=user.id,
            credential_delivery_status="sent",
            email_verified_at=utc_now(),
        )
    )
    db_session.commit()
    client_login = login(api_client, user.email, "portal-client-password-2026")
    client_headers = {"Authorization": f"Bearer {client_login['access_token']}"}

    assert api_client.get(
        f"/api/v1/clinics/{clinic.id}/clients", headers=client_headers
    ).status_code == 404
    assert api_client.get(
        f"/api/v1/clinics/{clinic.id}/client-portal/profile", headers=client_headers
    ).json()["id"] == str(client.id)
    assert api_client.get(
        f"/api/v1/clinics/{clinic.id}/client-portal/profile", headers=headers
    ).status_code == 404

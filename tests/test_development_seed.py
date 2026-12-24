from datetime import timedelta

from sqlalchemy import func, select

from app.models import (
    AuthSession,
    Client,
    Clinic,
    ClinicMembership,
    Professional,
    QuestionnaireVersion,
    User,
    WorkDay,
    utc_now,
)
from app.security import hash_token, verify_password
from scripts.seed_development import ensure_synthetic_records


def test_synthetic_development_seed_is_idempotent(db_session):
    values = {
        "clinic_name": "Clínica MEDFICHA Sintética",
        "admin_email": "hefesto.admin@example.test",
        "admin_name": "Admin Sintético",
        "admin_password": "development-test-password-2026",
    }

    first = ensure_synthetic_records(db_session, **values)
    second = ensure_synthetic_records(db_session, **values)

    assert first == second
    clinic_id, user_id, client_id, professional_id = first
    assert db_session.get(Clinic, clinic_id).public_booking_enabled is True
    assert db_session.get(User, user_id) is not None
    assert db_session.get(Client, client_id).full_name == "Cliente Sintético 001"
    assert db_session.get(Professional, professional_id).full_name == "Profissional Sintético 001"
    assert db_session.scalar(
        select(ClinicMembership).where(
            ClinicMembership.clinic_id == clinic_id,
            ClinicMembership.user_id == user_id,
            ClinicMembership.role == "owner",
        )
    ) is not None
    questionnaire = db_session.scalar(
        select(QuestionnaireVersion).where(
            QuestionnaireVersion.clinic_id == clinic_id,
            QuestionnaireVersion.version == 2,
        )
    )
    assert questionnaire is not None and questionnaire.is_published is True
    assert questionnaire.schema_json["version"] == 2
    assert db_session.scalar(
        select(func.count()).select_from(WorkDay).where(WorkDay.professional_id == professional_id)
    ) == 5
    assert db_session.scalar(
        select(func.count()).select_from(Client).where(Client.clinic_id == clinic_id)
    ) == 1


def test_synthetic_admin_password_is_refreshed_from_development_secret(db_session):
    values = {
        "clinic_name": "Clínica MEDFICHA Sintética",
        "admin_email": "hefesto.admin@example.test",
        "admin_name": "Admin Sintético",
        "admin_password": "development-test-password-2026",
    }
    _, user_id, _, _ = ensure_synthetic_records(db_session, **values)
    rotated = {**values, "admin_password": "rotated-development-password-2026"}

    ensure_synthetic_records(db_session, **rotated)

    admin = db_session.get(User, user_id)
    assert admin is not None
    assert verify_password(rotated["admin_password"], admin.password_hash)
    assert not verify_password(values["admin_password"], admin.password_hash)


def test_seed_prepares_exclusive_synthetic_attendant_without_rotating_existing_password(db_session):
    values = {
        "clinic_name": "Clínica MEDFICHA Atendente Sintética",
        "admin_email": "hefesto.owner@example.test",
        "admin_name": "Owner Sintético",
        "admin_password": "development-test-password-2026",
        "attendant_email": "atendente.os006@medficha.test",
        "attendant_name": "Atendente Sintético OS-006",
        "attendant_password": "synthetic-attendant-password-2026",
    }
    clinic_id, _, _, _ = ensure_synthetic_records(db_session, **values)
    rotated = {**values, "attendant_password": "ignored-after-creation-password-2026"}
    ensure_synthetic_records(db_session, **rotated)
    attendant = db_session.query(User).filter_by(email=values["attendant_email"]).one()
    memberships = (
        db_session.query(ClinicMembership).filter_by(user_id=attendant.id, is_active=True).all()
    )
    assert len(memberships) == 1
    assert memberships[0].clinic_id == clinic_id
    assert memberships[0].role == "attendant"
    assert verify_password(values["attendant_password"], attendant.password_hash)
    assert not verify_password(rotated["attendant_password"], attendant.password_hash)


def test_seed_rebinds_only_the_single_master_and_revokes_old_sessions(db_session):
    values = {
        "clinic_name": "Clínica MEDFICHA Rebind Sintética",
        "admin_email": "old-admin@example.test",
        "admin_name": "Admin Sintético",
        "admin_password": "original-admin-password-2026",
    }
    clinic_id, user_id, _, _ = ensure_synthetic_records(db_session, **values)
    session = AuthSession(
        user_id=user_id,
        token_hash=hash_token("synthetic-seed-session"),
        expires_at=utc_now() + timedelta(hours=1),
    )
    db_session.add(session)
    db_session.commit()

    rotated = {
        **values,
        "admin_email": "new-admin@example.test",
        "admin_password": "new-admin-password-2026",
    }
    ensure_synthetic_records(db_session, **rotated)

    admin = db_session.get(User, user_id)
    assert admin is not None and admin.email == "new-admin@example.test"
    assert verify_password(rotated["admin_password"], admin.password_hash)
    db_session.refresh(session)
    assert session.revoked_at is not None
    membership = db_session.scalar(
        select(ClinicMembership).where(
            ClinicMembership.clinic_id == clinic_id,
            ClinicMembership.user_id == user_id,
        )
    )
    assert membership is not None and membership.role == "owner" and membership.is_active


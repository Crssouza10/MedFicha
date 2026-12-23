from sqlalchemy import func, select

from app.models import Client, Clinic, ClinicMembership, Professional, QuestionnaireVersion, User, WorkDay
from app.security import verify_password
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
            QuestionnaireVersion.version == 1,
        )
    )
    assert questionnaire is not None and questionnaire.is_published is True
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

import os
from datetime import time
from uuid import UUID

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_session_factory
from app.models import (
    Client,
    Clinic,
    ClinicMembership,
    Professional,
    QuestionnaireVersion,
    User,
    WorkDay,
)
from app.questionnaire import QUESTIONNAIRE_V1
from app.security import hash_password


def ensure_synthetic_records(
    db: Session,
    *,
    clinic_name: str,
    admin_email: str,
    admin_name: str,
    admin_password: str,
) -> tuple[UUID, UUID, UUID, UUID]:
    normalized_email = admin_email.strip().lower()
    clinic = db.scalar(select(Clinic).where(Clinic.name == clinic_name))
    if clinic is None:
        clinic = Clinic(name=clinic_name)
        db.add(clinic)
        db.flush()
    clinic.is_active = True
    clinic.public_booking_enabled = True

    admin = db.scalar(select(User).where(User.email == normalized_email))
    if admin is None:
        admin = User(
            email=normalized_email,
            full_name=admin_name.strip(),
            password_hash=hash_password(admin_password),
        )
        db.add(admin)
        db.flush()
    else:
        admin.full_name = admin_name.strip()
        admin.password_hash = hash_password(admin_password)
        admin.is_active = True

    membership = db.scalar(
        select(ClinicMembership).where(
            ClinicMembership.clinic_id == clinic.id,
            ClinicMembership.user_id == admin.id,
        )
    )
    if membership is None:
        db.add(ClinicMembership(clinic_id=clinic.id, user_id=admin.id, role="owner"))
    else:
        membership.role = "owner"
        membership.is_active = True

    questionnaire = db.scalar(
        select(QuestionnaireVersion).where(
            QuestionnaireVersion.clinic_id == clinic.id,
            QuestionnaireVersion.version == 1,
        )
    )
    if questionnaire is None:
        questionnaire = QuestionnaireVersion(
            clinic_id=clinic.id,
            version=1,
            title=QUESTIONNAIRE_V1["title"],
            schema_json=QUESTIONNAIRE_V1,
            is_published=True,
        )
        db.add(questionnaire)
    else:
        questionnaire.title = QUESTIONNAIRE_V1["title"]
        questionnaire.schema_json = QUESTIONNAIRE_V1
        questionnaire.is_published = True

    client_name = "Cliente Sintético 001"
    client = db.scalar(
        select(Client).where(
            Client.clinic_id == clinic.id,
            Client.full_name == client_name,
        )
    )
    if client is None:
        client = Client(
            clinic_id=clinic.id,
            full_name=client_name,
            phone="+55 11 90000-0001",
            gender="Não informado",
            observations="Registro exclusivamente sintético para testes de desenvolvimento.",
        )
        db.add(client)

    professional_name = "Profissional Sintético 001"
    professional = db.scalar(
        select(Professional).where(
            Professional.clinic_id == clinic.id,
            Professional.full_name == professional_name,
        )
    )
    if professional is None:
        professional = Professional(
            clinic_id=clinic.id,
            full_name=professional_name,
            phone="+55 11 90000-0002",
            specialty="Odontologia",
            registration="TESTE-DEV-001",
        )
        db.add(professional)
        db.flush()

    existing_days = set(
        db.scalars(
            select(WorkDay.weekday).where(
                WorkDay.clinic_id == clinic.id,
                WorkDay.professional_id == professional.id,
            )
        )
    )
    for weekday in range(5):
        if weekday not in existing_days:
            db.add(
                WorkDay(
                    clinic_id=clinic.id,
                    professional_id=professional.id,
                    weekday=weekday,
                    work_start=time(8, 0),
                    work_end=time(17, 0),
                    break_start=time(12, 0),
                    break_end=time(13, 0),
                )
            )

    db.commit()
    return clinic.id, admin.id, client.id, professional.id


def main() -> None:
    settings = get_settings()
    if settings.app_env.strip().lower() != "development":
        raise SystemExit("Synthetic seed is allowed only when APP_ENV=development.")

    seed_enabled = os.environ.get("MEDFICHA_SEED_SYNTHETIC_DATA", "").lower() == "true"
    values = {
        "MEDFICHA_DEV_CLINIC_NAME": os.environ.get("MEDFICHA_DEV_CLINIC_NAME", ""),
        "MEDFICHA_DEV_ADMIN_EMAIL": os.environ.get("MEDFICHA_DEV_ADMIN_EMAIL", ""),
        "MEDFICHA_DEV_ADMIN_NAME": os.environ.get("MEDFICHA_DEV_ADMIN_NAME", ""),
        "MEDFICHA_DEV_ADMIN_PASSWORD": os.environ.get("MEDFICHA_DEV_ADMIN_PASSWORD", ""),
    }
    if not seed_enabled:
        if any(values.values()):
            raise SystemExit("Synthetic seed variables are set while MEDFICHA_SEED_SYNTHETIC_DATA is disabled.")
        print("Development synthetic seed disabled; no records created.")
        return
    if not all(value.strip() for value in values.values()):
        raise SystemExit("The enabled synthetic seed requires all MEDFICHA_DEV_* values.")
    if len(values["MEDFICHA_DEV_ADMIN_PASSWORD"]) < 12:
        raise SystemExit("The synthetic development admin password must be at least 12 characters.")

    factory = get_session_factory()
    if factory is None:
        raise SystemExit("DATABASE_URL is required for the synthetic development seed.")
    with factory() as db:
        clinic_id, user_id, client_id, professional_id = ensure_synthetic_records(
            db,
            clinic_name=values["MEDFICHA_DEV_CLINIC_NAME"].strip(),
            admin_email=values["MEDFICHA_DEV_ADMIN_EMAIL"],
            admin_name=values["MEDFICHA_DEV_ADMIN_NAME"].strip(),
            admin_password=values["MEDFICHA_DEV_ADMIN_PASSWORD"],
        )
    print(
        "Synthetic development data ensured. "
        f"Clinic {clinic_id}, admin {user_id}, client {client_id}, professional {professional_id}."
    )


if __name__ == "__main__":
    main()

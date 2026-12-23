import os
from datetime import time
from uuid import UUID

from sqlalchemy import func, select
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
from app.questionnaire import QUESTIONNAIRE_V2
from app.security import hash_password


def ensure_synthetic_records(
    db: Session,
    *,
    clinic_name: str,
    admin_email: str,
    admin_name: str,
    admin_password: str,
    attendant_email: str | None = None,
    attendant_name: str | None = None,
    attendant_password: str | None = None,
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
            QuestionnaireVersion.version == 2,
        )
    )
    if questionnaire is None:
        questionnaire = QuestionnaireVersion(
            clinic_id=clinic.id,
            version=2,
            title=QUESTIONNAIRE_V2["title"],
            schema_json=QUESTIONNAIRE_V2,
            is_published=True,
        )
        db.add(questionnaire)
    else:
        if questionnaire.schema_json != QUESTIONNAIRE_V2:
            raise ValueError(
                "Published questionnaire versions are immutable. Create a new version for schema changes."
            )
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

    if any((attendant_email, attendant_name, attendant_password)):
        if not all((attendant_email, attendant_name, attendant_password)):
            raise ValueError("All synthetic attendant credential fields must be set together.")
        normalized_attendant_email = attendant_email.strip().lower()
        if not normalized_attendant_email.endswith(("@example.test", "@medficha.test")):
            raise ValueError("Synthetic attendant email must use a reserved test domain.")
        attendant = db.scalar(select(User).where(User.email == normalized_attendant_email))
        if attendant is None:
            attendant = User(
                email=normalized_attendant_email,
                full_name=attendant_name.strip(),
                password_hash=hash_password(attendant_password),
            )
            db.add(attendant)
            db.flush()
        memberships = list(
            db.scalars(select(ClinicMembership).where(ClinicMembership.user_id == attendant.id))
        )
        if memberships and any(
            item.clinic_id != clinic.id or item.role != "attendant" for item in memberships
        ):
            raise ValueError("The synthetic attendant account is already assigned a different role.")
        membership = next((item for item in memberships if item.clinic_id == clinic.id), None)
        if membership is None:
            db.add(ClinicMembership(clinic_id=clinic.id, user_id=attendant.id, role="attendant"))
        else:
            membership.is_active = True

    total_clients = db.scalar(
        select(func.count()).select_from(Client).where(Client.clinic_id == clinic.id)
    ) or 0
    marked_synthetic = db.scalar(
        select(func.count())
        .select_from(Client)
        .where(
            Client.clinic_id == clinic.id,
            (Client.full_name.ilike("Cliente Sintético%"))
            | (Client.full_name.ilike("Teste Sintético%"))
            | (Client.observations.ilike("%sintético%")),
        )
    ) or 0
    attendant_count = db.scalar(
        select(func.count())
        .select_from(ClinicMembership)
        .where(
            ClinicMembership.clinic_id == clinic.id,
            ClinicMembership.role == "attendant",
            ClinicMembership.is_active.is_(True),
        )
    ) or 0

    db.commit()
    print(
        "DEV_RECORD_SCREEN "
        f"total_clients={total_clients} marked_synthetic={marked_synthetic} "
        f"unverified={total_clients - marked_synthetic} active_attendants={attendant_count}"
    )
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
    attendant_values = {
        "MEDFICHA_DEV_ATTENDANT_EMAIL": os.environ.get("MEDFICHA_DEV_ATTENDANT_EMAIL", ""),
        "MEDFICHA_DEV_ATTENDANT_NAME": os.environ.get("MEDFICHA_DEV_ATTENDANT_NAME", ""),
        "MEDFICHA_DEV_ATTENDANT_PASSWORD": os.environ.get("MEDFICHA_DEV_ATTENDANT_PASSWORD", ""),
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
    if any(attendant_values.values()) and not all(value.strip() for value in attendant_values.values()):
        raise SystemExit("The optional synthetic attendant requires all MEDFICHA_DEV_ATTENDANT_* values.")
    if attendant_values["MEDFICHA_DEV_ATTENDANT_PASSWORD"] and len(
        attendant_values["MEDFICHA_DEV_ATTENDANT_PASSWORD"]
    ) < 20:
        raise SystemExit("The synthetic attendant password must be at least 20 characters.")

    factory = get_session_factory()
    if factory is None:
        raise SystemExit("DATABASE_URL is required for the synthetic development seed.")
    with factory() as db:
        ensure_synthetic_records(
            db,
            clinic_name=values["MEDFICHA_DEV_CLINIC_NAME"].strip(),
            admin_email=values["MEDFICHA_DEV_ADMIN_EMAIL"],
            admin_name=values["MEDFICHA_DEV_ADMIN_NAME"].strip(),
            admin_password=values["MEDFICHA_DEV_ADMIN_PASSWORD"],
            attendant_email=attendant_values["MEDFICHA_DEV_ATTENDANT_EMAIL"] or None,
            attendant_name=attendant_values["MEDFICHA_DEV_ATTENDANT_NAME"] or None,
            attendant_password=attendant_values["MEDFICHA_DEV_ATTENDANT_PASSWORD"] or None,
        )
    print("Synthetic development data ensured.")


if __name__ == "__main__":
    main()

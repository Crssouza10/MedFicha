import uuid

from sqlalchemy.orm import Session

from app.models import Clinic, ClinicMembership, Client, User
from app.security import hash_password


def create_member(
    db: Session,
    role: str = "owner",
    email: str | None = None,
) -> tuple[Clinic, User]:
    clinic = Clinic(name="Clínica Sintética")
    user = User(
        email=email or f"user-{uuid.uuid4().hex[:8]}@example.test",
        full_name="Usuário Sintético",
        password_hash=hash_password("correct-horse-battery-staple"),
    )
    db.add_all([clinic, user])
    db.flush()
    db.add(ClinicMembership(clinic_id=clinic.id, user_id=user.id, role=role))
    db.commit()
    return clinic, user


def create_client(db: Session, clinic_id: uuid.UUID) -> Client:
    client = Client(clinic_id=clinic_id, full_name="Paciente Sintético")
    db.add(client)
    db.commit()
    return client

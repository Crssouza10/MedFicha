import argparse
from getpass import getpass

from sqlalchemy import select

from app.database import get_session_factory
from app.models import Clinic, ClinicMembership, QuestionnaireVersion, User
from app.questionnaire import QUESTIONNAIRE_V1
from app.security import hash_password


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Create a clinic and its first owner after the reviewed migration is applied."
    )
    parser.add_argument("--clinic-name", required=True)
    parser.add_argument("--email", required=True)
    parser.add_argument("--full-name", required=True)
    args = parser.parse_args()

    password = getpass("New owner password (12+ characters): ")
    confirmation = getpass("Confirm password: ")
    if password != confirmation:
        raise SystemExit("Passwords do not match.")
    try:
        password_hash = hash_password(password)
    except ValueError as exc:
        raise SystemExit(str(exc)) from exc

    factory = get_session_factory()
    if factory is None:
        raise SystemExit("Set DATABASE_URL to the intended development database first.")

    with factory() as db:
        normalized_email = args.email.strip().lower()
        if db.scalar(select(User).where(User.email == normalized_email)):
            raise SystemExit("An account with this email already exists.")
        clinic = Clinic(name=args.clinic_name.strip())
        user = User(
            email=normalized_email,
            full_name=args.full_name.strip(),
            password_hash=password_hash,
        )
        db.add_all([clinic, user])
        db.flush()
        db.add(ClinicMembership(clinic_id=clinic.id, user_id=user.id, role="owner"))
        db.add(
            QuestionnaireVersion(
                clinic_id=clinic.id,
                version=1,
                title=QUESTIONNAIRE_V1["title"],
                schema_json=QUESTIONNAIRE_V1,
                is_published=False,
            )
        )
        db.commit()
        print(f"Created development clinic {clinic.id} and owner user {user.id}.")
        print("The questionnaire is unpublished until its privacy notice and content are reviewed.")


if __name__ == "__main__":
    main()

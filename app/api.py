import secrets
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, status
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import Identity, get_identity, require_clinic_role
from app.models import (
    Anamnesis,
    AuditEvent,
    Client,
    ClinicMembership,
    PublicIntakeToken,
    QuestionnaireVersion,
    utc_now,
)
from app.questionnaire import validate_answers
from app.schemas import (
    AnswersRequest,
    IntakeConfirmation,
    IntakeLinkRequest,
    IntakeLinkResponse,
    IntakeLinkRevoked,
    IntakeView,
)
from app.security import hash_token

router = APIRouter(prefix="/api/v1", tags=["clinic data"])
STAFF_ROLES = ("owner", "admin", "attendant")


@router.post(
    "/clinics/{clinic_id}/intake-links",
    response_model=IntakeLinkResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_intake_link(
    clinic_id: UUID,
    payload: IntakeLinkRequest,
    identity: Identity = Depends(get_identity),
    membership: ClinicMembership = Depends(require_clinic_role(*STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> IntakeLinkResponse:
    client = db.scalar(
        select(Client).where(Client.id == payload.client_id, Client.clinic_id == clinic_id)
    )
    questionnaire = db.scalar(
        select(QuestionnaireVersion)
        .where(
            QuestionnaireVersion.clinic_id == clinic_id,
            QuestionnaireVersion.is_published.is_(True),
        )
        .order_by(QuestionnaireVersion.version.desc())
    )
    if client is None or questionnaire is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Client or published questionnaire not found.",
        )

    raw_token = secrets.token_urlsafe(32)
    expires_at = datetime.now(timezone.utc) + timedelta(hours=payload.expires_in_hours)
    anamnesis = Anamnesis(
        clinic_id=clinic_id,
        client_id=client.id,
        questionnaire_version_id=questionnaire.id,
        created_by_user_id=identity.user.id,
        status="sent",
        answers_json={},
    )
    db.add(anamnesis)
    db.flush()
    access = PublicIntakeToken(
        clinic_id=clinic_id,
        anamnesis_id=anamnesis.id,
        created_by_user_id=identity.user.id,
        token_hash=hash_token(raw_token),
        expires_at=expires_at,
    )
    db.add(access)
    db.add(
        AuditEvent(
            clinic_id=clinic_id,
            actor_user_id=identity.user.id,
            action="intake.link_created",
            object_type="anamnesis",
            object_id=str(anamnesis.id),
            details={"role": membership.role, "expires_at": expires_at.isoformat()},
        )
    )
    db.commit()
    return IntakeLinkResponse(id=access.id, token=raw_token, expires_at=expires_at)


@router.post(
    "/clinics/{clinic_id}/intake-links/{token_id}/revoke",
    response_model=IntakeLinkRevoked,
)
def revoke_intake_link(
    clinic_id: UUID,
    token_id: UUID,
    identity: Identity = Depends(get_identity),
    db: Session = Depends(get_db),
    membership: ClinicMembership = Depends(require_clinic_role(*STAFF_ROLES)),
) -> IntakeLinkRevoked:
    access = db.scalar(
        select(PublicIntakeToken)
        .where(
            PublicIntakeToken.id == token_id,
            PublicIntakeToken.clinic_id == clinic_id,
        )
        .with_for_update()
    )
    if access is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Link not found.")
    if access.revoked_at is None and access.consumed_at is None:
        access.revoked_at = utc_now()
        db.add(
            AuditEvent(
                clinic_id=clinic_id,
                actor_user_id=identity.user.id,
                action="intake.link_revoked",
                object_type="anamnesis",
                object_id=str(access.anamnesis_id),
                details={"role": membership.role},
            )
        )
        db.commit()
    return IntakeLinkRevoked(id=access.id, revoked=access.revoked_at is not None)


@dataclass(frozen=True)
class IntakeContext:
    access: PublicIntakeToken
    anamnesis: Anamnesis
    questionnaire: QuestionnaireVersion


def _load_intake_context(
    authorization: str | None,
    db: Session,
    *,
    lock_token: bool,
) -> IntakeContext:
    if not authorization:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Intake token required.")
    scheme, separator, raw_token = authorization.partition(" ")
    if not separator or scheme.lower() != "intake" or not raw_token:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Intake token required.")
    token_query = select(PublicIntakeToken).where(
        PublicIntakeToken.token_hash == hash_token(raw_token)
    )
    if lock_token:
        token_query = token_query.with_for_update()
    access = db.scalar(token_query)
    now = datetime.now(timezone.utc)
    expires_at = access.expires_at if access is not None else None
    if expires_at is not None and expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if (
        access is None
        or access.revoked_at is not None
        or access.consumed_at is not None
        or expires_at <= now
    ):
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Intake link is unavailable.")
    anamnesis = db.get(Anamnesis, access.anamnesis_id)
    if anamnesis is None or anamnesis.status == "revoked":
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Intake link is unavailable.")
    questionnaire = db.get(QuestionnaireVersion, anamnesis.questionnaire_version_id)
    if questionnaire is None:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Questionnaire not found.")
    return IntakeContext(access, anamnesis, questionnaire)


def get_intake_context(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> IntakeContext:
    return _load_intake_context(authorization, db, lock_token=False)


def get_locked_intake_context(
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> IntakeContext:
    return _load_intake_context(authorization, db, lock_token=True)


public_router = APIRouter(prefix="/api/v1/public/intake", tags=["public intake"])


@public_router.get("", response_model=IntakeView)
def read_intake(context: IntakeContext = Depends(get_intake_context)) -> IntakeView:
    return IntakeView(
        questionnaire_version=context.questionnaire.version,
        title=context.questionnaire.title,
        questionnaire_schema=context.questionnaire.schema_json,
        status=context.anamnesis.status,
        answers=context.anamnesis.answers_json,
    )


@public_router.put("/answers", status_code=status.HTTP_204_NO_CONTENT)
def save_answers(
    payload: AnswersRequest,
    context: IntakeContext = Depends(get_locked_intake_context),
    db: Session = Depends(get_db),
) -> None:
    try:
        validate_answers(context.questionnaire.schema_json, payload.answers)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    context.anamnesis.answers_json = payload.answers
    context.anamnesis.status = "in_progress"
    db.add(
        AuditEvent(
            clinic_id=context.access.clinic_id,
            action="intake.answers_saved",
            object_type="anamnesis",
            object_id=str(context.anamnesis.id),
            details={"field_count": len(payload.answers)},
        )
    )
    db.commit()


@public_router.post("/confirm", response_model=IntakeConfirmation)
def confirm_intake(
    context: IntakeContext = Depends(get_locked_intake_context),
    db: Session = Depends(get_db),
) -> IntakeConfirmation:
    if not context.anamnesis.answers_json:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Save at least one answer before confirmation.",
        )
    client = db.scalar(
        select(Client)
        .where(
            Client.id == context.anamnesis.client_id,
            Client.clinic_id == context.access.clinic_id,
        )
        .with_for_update()
    )
    if client is None:
        raise HTTPException(status_code=404, detail="Cliente associado à ficha não encontrado.")

    answers = context.anamnesis.answers_json
    profile_fields = (
        ("phone", "telefone"),
        ("email", "email"),
        ("address", "endereco"),
        ("postal_code", "cep"),
        ("city", "cidade"),
    )
    filled_fields: list[str] = []
    for field_name, answer_key in profile_fields:
        value = str(answers.get(answer_key) or "").strip()
        if value and not getattr(client, field_name):
            setattr(client, field_name, value)
            filled_fields.append(field_name)

    birth_value = answers.get("data_nascimento")
    if birth_value and client.birth_date is None:
        client.birth_date = date.fromisoformat(birth_value)
        filled_fields.append("birth_date")

    cpf_value = str(answers.get("cpf") or "").strip()
    cpf_digits = "".join(character for character in cpf_value if character.isdigit())
    if cpf_digits and len(cpf_digits) == 11 and client.cpf is None:
        normalized_existing_cpf = func.replace(
            func.replace(
                func.replace(func.replace(Client.cpf, ".", ""), "-", ""),
                "/",
                "",
            ),
            " ",
            "",
        )
        duplicate = db.scalar(
            select(Client.id).where(
                Client.clinic_id == context.access.clinic_id,
                Client.id != client.id,
                normalized_existing_cpf == cpf_digits,
            )
        )
        if duplicate is None:
            client.cpf = cpf_digits
            filled_fields.append("cpf")

    now = utc_now()
    context.anamnesis.status = "confirmed"
    context.anamnesis.confirmed_at = now
    context.access.consumed_at = now
    db.add(
        AuditEvent(
            clinic_id=context.access.clinic_id,
            action="intake.confirmed",
            object_type="anamnesis",
            object_id=str(context.anamnesis.id),
            details={
                "questionnaire_version": context.questionnaire.version,
                "client_profile_fields_filled": filled_fields,
            },
        )
    )
    db.commit()

    return IntakeConfirmation(
        id=context.anamnesis.id,
        status=context.anamnesis.status,
        confirmed_at=now,
    )

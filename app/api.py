import secrets
from collections.abc import Callable
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone
from urllib.parse import urlsplit, urlunsplit
from uuid import UUID

from fastapi import APIRouter, Depends, Header, HTTPException, Request, status
from sqlalchemy import func, select, update
from sqlalchemy.orm import Session

from app.database import get_db
from app.dependencies import Identity, get_identity, require_clinic_role
from app.email_service import send_transactional_email
from app.models import (
    Anamnesis,
    AuditEvent,
    AuthSession,
    Client,
    ClientAccount,
    Clinic,
    ClinicMembership,
    PasswordResetToken,
    PublicIntakeToken,
    QuestionnaireVersion,
    User,
    utc_now,
)
from app.normalization import normalize_phone_br
from app.public_rate_limit import public_rate_limiter
from app.questionnaire import clinic_today, normalize_personal_answers, validate_answers
from app.schemas import (
    AnswersRequest,
    IntakeConfirmation,
    IntakeLinkRequest,
    IntakeLinkResponse,
    IntakeLinkRevoked,
    IntakeView,
    IntakeWhatsAppRequest,
    IntakeWhatsAppResponse,
    PasswordResetConfirmRequest,
    PasswordResetConfirmResponse,
    PasswordResetRequest,
    PasswordResetResponse,
)
from app.security import hash_password, hash_token

router = APIRouter(prefix="/api/v1", tags=["clinic data"])
STAFF_ROLES = ("owner", "admin", "attendant")
DEVELOPMENT_INTAKE_ORIGIN = "https://medficha-git-development-carlos-roberto1.vercel.app"


def intake_public_base() -> str:
    from app.config import get_settings

    settings = get_settings()
    development = settings.app_env.strip().lower() in {"development", "test"}
    configured = settings.public_app_url.strip() or (DEVELOPMENT_INTAKE_ORIGIN if development else "")
    try:
        parsed = urlsplit(configured)
    except ValueError:
        raise HTTPException(status_code=503, detail="Endereço da ficha indisponível.") from None
    if (
        parsed.scheme != "https"
        or not parsed.hostname
        or parsed.username is not None
        or parsed.password is not None
        or parsed.path not in ("", "/")
        or parsed.query
        or parsed.fragment
        or (development and configured.rstrip("/") != DEVELOPMENT_INTAKE_ORIGIN)
    ):
        raise HTTPException(status_code=503, detail="Endereço da ficha indisponível.")
    return urlunsplit((parsed.scheme, parsed.netloc, "/", "", ""))

PASSWORD_RESET_TTL = timedelta(minutes=20)
PASSWORD_RESET_MESSAGE = (
    "Se o e-mail estiver vinculado a uma conta ativa, as instruções serão enviadas."
)


def send_password_reset_email(email: str, token: str) -> bool:
    """Send a password reset link identifying the account without clinical details."""
    from app.config import get_settings

    base_url = get_settings().public_app_url.rstrip("/")
    if not base_url:
        return False
    body = (
        f"Foi solicitada a redefinição de senha para a conta MEDFICHA {email}.\n\n"
        f"Use este link temporário e individual: {base_url}/#password-reset={token}\n\n"
        "O link expira em 20 minutos e pode ser utilizado uma única vez. "
        "Se você não solicitou a redefinição, ignore esta mensagem."
    )
    return send_transactional_email(
        email,
        "Redefinição de senha MEDFICHA",
        body,
    )


@router.post("/auth/password-reset/request", response_model=PasswordResetResponse)
def request_password_reset(
    payload: PasswordResetRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> PasswordResetResponse:
    public_rate_limiter.check_request(
        request, "password-reset-request", limit=10, window_seconds=900
    )
    public_rate_limiter.check_key(
        "password-reset-email", hash_token(payload.email), limit=3, window_seconds=3600
    )
    user = db.scalar(select(User).where(User.email == payload.email, User.is_active.is_(True)).with_for_update())
    if user is not None:
        now = utc_now()
        previous = db.scalars(
            select(PasswordResetToken)
            .where(
                PasswordResetToken.user_id == user.id,
                PasswordResetToken.used_at.is_(None),
                PasswordResetToken.revoked_at.is_(None),
            )
            .with_for_update()
        )
        for item in previous:
            item.revoked_at = now
        raw_token = secrets.token_urlsafe(32)
        reset_access = PasswordResetToken(
                user_id=user.id,
                token_hash=hash_token(raw_token),
                expires_at=now + PASSWORD_RESET_TTL,
            )
        db.add(reset_access)
        db.commit()
        if send_password_reset_email(user.email, raw_token) is False:
            reset_access.revoked_at = utc_now()
            db.commit()
    return PasswordResetResponse(message=PASSWORD_RESET_MESSAGE)


@router.post("/auth/password-reset/confirm", response_model=PasswordResetConfirmResponse)
def confirm_password_reset(
    payload: PasswordResetConfirmRequest,
    request: Request,
    db: Session = Depends(get_db),
) -> PasswordResetConfirmResponse:
    public_rate_limiter.check_request(
        request, "password-reset-confirm", limit=10, window_seconds=900
    )
    token_query = select(PasswordResetToken).where(PasswordResetToken.token_hash == hash_token(payload.token))
    user_id = db.scalar(token_query.with_only_columns(PasswordResetToken.user_id))
    if user_id is None:
        raise HTTPException(status_code=400, detail="Link inválido ou expirado.")
    # Keep the lock order shared with reset requests and serialize login with password changes.
    user = db.scalar(select(User).where(User.id == user_id).with_for_update())
    access = db.scalar(token_query.with_for_update())
    now = utc_now()
    expires_at = access.expires_at if access is not None else None
    if expires_at is not None and expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if (
        user is None
        or not user.is_active
        or user.email != payload.email
        or access is None
        or access.used_at is not None
        or access.revoked_at is not None
        or expires_at <= now
    ):
        raise HTTPException(status_code=400, detail="Link inválido ou expirado.")
    user.password_hash = hash_password(payload.new_password)
    user.must_change_password = False
    user.temporary_password_expires_at = None
    access.used_at = now
    for account in db.scalars(
        select(ClientAccount).where(ClientAccount.user_id == user.id)
    ):
        account.email_verified_at = now
    for membership in db.scalars(
        select(ClinicMembership).where(ClinicMembership.user_id == user.id)
    ):
        membership.email_verified_at = now
    db.execute(
        update(AuthSession)
        .where(AuthSession.user_id == user.id, AuthSession.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    db.add(AuditEvent(
        actor_user_id=user.id,
        action="auth.password_reset",
        object_type="user",
        object_id=str(user.id),
        details={},
    ))
    db.commit()
    return PasswordResetConfirmResponse(message="Senha atualizada. Entre novamente no sistema.", email=user.email)


def latest_published_questionnaire(db: Session, clinic_id: UUID) -> QuestionnaireVersion | None:
    return db.scalar(
        select(QuestionnaireVersion)
        .where(
            QuestionnaireVersion.clinic_id == clinic_id,
            QuestionnaireVersion.is_published.is_(True),
        )
        .order_by(QuestionnaireVersion.version.desc())
    )


def issue_intake_link(
    db: Session,
    *,
    clinic_id: UUID,
    client: Client,
    questionnaire: QuestionnaireVersion,
    user: User,
    expires_in_hours: int,
    initial_status: str = "sent",
) -> tuple[PublicIntakeToken, str]:
    raw_token = secrets.token_urlsafe(32)
    anamnesis = Anamnesis(
        clinic_id=clinic_id,
        client_id=client.id,
        questionnaire_version_id=questionnaire.id,
        created_by_user_id=user.id,
        status=initial_status,
        answers_json={},
    )
    db.add(anamnesis)
    db.flush()
    access = PublicIntakeToken(
        clinic_id=clinic_id,
        anamnesis_id=anamnesis.id,
        token_hash=hash_token(raw_token),
        expires_at=utc_now() + timedelta(hours=expires_in_hours),
    )
    db.add(access)
    db.flush()
    return access, raw_token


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
    questionnaire = latest_published_questionnaire(db, clinic_id)
    if client is None or questionnaire is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Client or published questionnaire not found.",
        )

    base_url = intake_public_base()
    access, raw_token = issue_intake_link(
        db, clinic_id=clinic_id, client=client, questionnaire=questionnaire,
        user=identity.user, expires_in_hours=payload.expires_in_hours,
    )
    db.add(
        AuditEvent(
            clinic_id=clinic_id,
            actor_user_id=identity.user.id,
            action="intake.link_created",
            object_type="anamnesis",
            object_id=str(access.anamnesis_id),
            details={"role": membership.role, "expires_at": access.expires_at.isoformat()},
        )
    )
    db.commit()
    return IntakeLinkResponse(
        id=access.id,
        token=raw_token,
        expires_at=access.expires_at,
        url=f"{base_url}#intake={raw_token}",
        recipient_phone=client.phone,
    )


WHATSAPP_PRODUCTION_ONLY = (
    "O envio da Ficha de Anamnese pelo WhatsApp será realizado exclusivamente no ambiente de Produção."
)


def get_intake_whatsapp_sender() -> Callable[[str, str], bool] | None:
    """Adapter seam. A future authorized release must supply the real transport."""
    return None


def has_whatsapp_request(db: Session, clinic_id: UUID, client_id: UUID, request_id: UUID) -> bool:
    requests = select(AuditEvent).where(
        AuditEvent.clinic_id == clinic_id,
        AuditEvent.object_type == "client",
        AuditEvent.object_id == str(client_id),
        AuditEvent.action == "intake.whatsapp_requested",
    )
    if db.scalar(requests.where(AuditEvent.details["request_id"].as_string() == str(request_id)).limit(1)):
        return True
    latest = db.scalar(requests.order_by(AuditEvent.created_at.desc(), AuditEvent.id.desc()).limit(1))
    if latest is None:
        return False
    access = db.get(PublicIntakeToken, UUID(latest.details["access_id"]))
    if access is None or access.revoked_at is not None or access.consumed_at is not None:
        return False
    expiry = access.expires_at
    if expiry.tzinfo is None:
        expiry = expiry.replace(tzinfo=timezone.utc)
    return expiry > utc_now()


@router.post("/clinics/{clinic_id}/intake-whatsapp", response_model=IntakeWhatsAppResponse)
def send_intake_whatsapp(
    clinic_id: UUID,
    payload: IntakeWhatsAppRequest,
    identity: Identity = Depends(get_identity),
    _membership: ClinicMembership = Depends(require_clinic_role(*STAFF_ROLES)),
    db: Session = Depends(get_db),
) -> IntakeWhatsAppResponse:
    from app.config import get_settings

    if not get_settings().whatsapp_send_allowed:
        raise HTTPException(status_code=403, detail=WHATSAPP_PRODUCTION_ONLY)

    sender = get_intake_whatsapp_sender()
    if sender is None:
        raise HTTPException(status_code=503, detail="O envio pelo WhatsApp ainda não está configurado.")
    base_url = intake_public_base()
    if base_url.rstrip("/") == DEVELOPMENT_INTAKE_ORIGIN:
        raise HTTPException(status_code=503, detail="O endereço público de Produção da ficha não está configurado.")

    # Serializa novas solicitações por cliente, inclusive entre sessões ou instâncias.
    client = db.scalar(select(Client).where(
        Client.id == payload.client_id, Client.clinic_id == clinic_id, Client.is_active.is_(True)
    ).with_for_update())
    if client is None:
        raise HTTPException(status_code=404, detail="Cliente ativo não encontrado.")
    try:
        phone = normalize_phone_br(client.phone)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from None
    if phone is None:
        raise HTTPException(status_code=422, detail="O cliente não possui celular cadastrado.")
    if has_whatsapp_request(db, clinic_id, client.id, payload.request_id):
        raise HTTPException(status_code=409, detail="Já existe uma solicitação de envio para este cliente.")

    questionnaire = latest_published_questionnaire(db, clinic_id)
    if questionnaire is None:
        raise HTTPException(status_code=404, detail="Formulário publicado não encontrado.")
    access, raw_token = issue_intake_link(
        db, clinic_id=clinic_id, client=client, questionnaire=questionnaire,
        user=identity.user, expires_in_hours=24, initial_status="draft",
    )
    audit_data = {
        "clinic_id": clinic_id,
        "actor_user_id": identity.user.id,
        "object_type": "client",
        "object_id": str(client.id),
        "details": {"request_id": str(payload.request_id), "access_id": str(access.id)},
    }
    db.add(AuditEvent(action="intake.whatsapp_requested", **audit_data))
    db.commit()

    # Um erro de transporte é ambíguo. A solicitação permanece bloqueada para reenvio.
    try:
        accepted = sender(phone, f"{base_url}#intake={raw_token}")
    except Exception:
        accepted = None

    if accepted is False:
        access.revoked_at = utc_now()
    if accepted is True or accepted is False:
        db.execute(update(Anamnesis).where(
            Anamnesis.id == access.anamnesis_id, Anamnesis.status == "draft"
        ).values(status="sent" if accepted else "revoked"))
    outcome = "accepted" if accepted is True else "rejected" if accepted is False else "uncertain"
    db.add(AuditEvent(action=f"intake.whatsapp_{outcome}", **audit_data))
    db.commit()

    if accepted is False:
        raise HTTPException(status_code=502, detail="O provedor rejeitou o envio da ficha pelo WhatsApp.")
    if accepted is not True:
        raise HTTPException(status_code=502, detail="Não foi possível confirmar o envio da ficha pelo WhatsApp.")
    display_phone = phone.removeprefix("+55").replace(")", ") ", 1)
    return IntakeWhatsAppResponse(message=f"Ficha enviada com sucesso ao celular {display_phone}.")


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
def read_intake(
    context: IntakeContext = Depends(get_intake_context),
    db: Session = Depends(get_db),
) -> IntakeView:
    clinic_record = db.get(Clinic, context.access.clinic_id)
    if clinic_record is None:
        raise HTTPException(status_code=404, detail="Fluxo público indisponível.")
    return IntakeView(
        questionnaire_version=context.questionnaire.version,
        title=context.questionnaire.title,
        questionnaire_schema=context.questionnaire.schema_json,
        clinic_date=clinic_today(clinic_record.timezone_name),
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
        clinic = db.get(Clinic, context.access.clinic_id)
        if clinic is None:
            raise ValueError("Fluxo público indisponível.")
        normalized = normalize_personal_answers(
            payload.answers, clinic_date=clinic_today(clinic.timezone_name), require_all=True
        )
        previous_date = (context.anamnesis.answers_json or {}).get("data_ficha")
        if isinstance(previous_date, str):
            try:
                normalized["data_ficha"] = date.fromisoformat(previous_date).isoformat()
            except ValueError:
                pass
        validate_answers(context.questionnaire.schema_json, normalized, require_personal=True)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    prior_answers = dict(context.anamnesis.answers_json or {})
    prior_answers.update(normalized)
    context.anamnesis.answers_json = prior_answers
    context.anamnesis.status = "in_progress"
    db.add(
        AuditEvent(
            clinic_id=context.access.clinic_id,
            action="intake.answers_saved",
            object_type="anamnesis",
            object_id=str(context.anamnesis.id),
            details={"field_count": len(normalized)},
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

    clinic = db.get(Clinic, context.access.clinic_id)
    if clinic is None:
        raise HTTPException(status_code=404, detail="Fluxo público indisponível.")
    try:
        answers = normalize_personal_answers(
            context.anamnesis.answers_json,
            clinic_date=clinic_today(clinic.timezone_name),
            require_all=True,
        )
        saved_date = (context.anamnesis.answers_json or {}).get("data_ficha")
        if isinstance(saved_date, str):
            try:
                answers["data_ficha"] = date.fromisoformat(saved_date).isoformat()
            except ValueError:
                pass
        validate_answers(context.questionnaire.schema_json, answers, require_personal=True)
    except ValueError as exc:
        raise HTTPException(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, detail=str(exc)) from exc
    context.anamnesis.answers_json = answers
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
            client.cpf = str(answers.get("cpf") or "")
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


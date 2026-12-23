import secrets
from dataclasses import dataclass
from datetime import date, datetime, time, timedelta, timezone
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, Header, HTTPException, Query, Request, status
from sqlalchemy import func, or_, select, text
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.database import get_db
from app.functional_api import _appointment_response, _appointment_window, _integrity_conflict
from app.models import (
    Anamnesis,
    Appointment,
    AuditEvent,
    Client,
    Clinic,
    Professional,
    PublicBookingToken,
    QuestionnaireVersion,
    WorkDay,
    utc_now,
)
from app.questionnaire import clinic_today, normalize_personal_answers, validate_answers
from app.public_rate_limit import public_rate_limiter
from app.schemas import (
    AppointmentPayload,
    AppointmentResponse,
    PublicAppointmentPayload,
    PublicAvailabilityResponse,
    PublicBookingFlowResponse,
    PublicClientRegistrationPayload,
    PublicClinicSummary,
    PublicProfessionalSummary,
    PublicQuestionnaireResponse,
    WorkDayResponse,
)
from app.security import hash_token

router = APIRouter(prefix="/api/v1/public", tags=["public clinic booking"])
BOOKING_TOKEN_SCHEME = "Booking"
BOOKING_TOKEN_TTL = timedelta(minutes=30)
MAX_BOOKING_DAYS_AHEAD = 90


@dataclass(frozen=True)
class PublicBookingContext:
    access: PublicBookingToken
    client: Client


def _public_clinic_or_404(db: Session, clinic_id: UUID) -> Clinic:
    clinic = db.scalar(
        select(Clinic).where(
            Clinic.id == clinic_id,
            Clinic.is_active.is_(True),
            Clinic.public_booking_enabled.is_(True),
        )
    )
    if clinic is None:
        raise HTTPException(status_code=404, detail="Clínica pública não encontrada.")
    return clinic


def _national_phone_digits(value: str | None) -> str:
    digits = "".join(character for character in value or "" if character.isdigit())
    return digits[2:] if digits.startswith("55") and len(digits) == 13 else digits


def _booking_context(
    clinic_id: UUID,
    authorization: str | None,
    db: Session,
    *,
    lock_token: bool,
) -> PublicBookingContext:
    if not authorization:
        raise HTTPException(status_code=404, detail="Fluxo público indisponível.")
    scheme, separator, raw_token = authorization.partition(" ")
    if not separator or scheme.lower() != BOOKING_TOKEN_SCHEME.lower() or not raw_token:
        raise HTTPException(status_code=404, detail="Fluxo público indisponível.")

    query = select(PublicBookingToken).where(
        PublicBookingToken.clinic_id == clinic_id,
        PublicBookingToken.token_hash == hash_token(raw_token),
    )
    if lock_token:
        query = query.with_for_update()
    access = db.scalar(query)
    now = utc_now()
    expires_at = access.expires_at if access is not None else None
    if expires_at is not None and expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if (
        access is None
        or access.revoked_at is not None
        or access.consumed_at is not None
        or expires_at <= now
    ):
        raise HTTPException(status_code=404, detail="Fluxo público indisponível.")

    clinic = _public_clinic_or_404(db, clinic_id)
    client = db.scalar(
        select(Client).where(
            Client.id == access.client_id,
            Client.clinic_id == clinic.id,
            Client.is_active.is_(True),
        )
    )
    if client is None:
        raise HTTPException(status_code=404, detail="Fluxo público indisponível.")
    return PublicBookingContext(access=access, client=client)


def get_public_booking_context(
    clinic_id: UUID,
    request: Request,
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> PublicBookingContext:
    public_rate_limiter.check_request(
        request, "booking-context", limit=60, window_seconds=900
    )
    return _booking_context(clinic_id, authorization, db, lock_token=False)


def get_locked_public_booking_context(
    clinic_id: UUID,
    request: Request,
    authorization: str | None = Header(default=None),
    db: Session = Depends(get_db),
) -> PublicBookingContext:
    public_rate_limiter.check_request(
        request, "booking-context", limit=60, window_seconds=900
    )
    return _booking_context(clinic_id, authorization, db, lock_token=True)


def _validate_public_date(clinic: Clinic, appointment_date: date) -> None:
    try:
        zone = ZoneInfo(clinic.timezone_name)
    except ZoneInfoNotFoundError as exc:
        raise HTTPException(status_code=503, detail="Fuso horário da clínica inválido.") from exc
    today = datetime.now(zone).date()
    if appointment_date < today or appointment_date > today + timedelta(days=MAX_BOOKING_DAYS_AHEAD):
        raise HTTPException(
            status_code=422,
            detail=f"Escolha uma data entre hoje e os próximos {MAX_BOOKING_DAYS_AHEAD} dias.",
        )


@router.get("/clinics", response_model=list[PublicClinicSummary])
def list_public_clinics(
    request: Request,
    db: Session = Depends(get_db),
) -> list[PublicClinicSummary]:
    public_rate_limiter.check_request(
        request, "public-clinics", limit=120, window_seconds=900
    )
    clinics = db.scalars(
        select(Clinic)
        .where(
            Clinic.is_active.is_(True),
            Clinic.public_booking_enabled.is_(True),
        )
        .order_by(Clinic.name)
        .limit(100)
    )
    return [PublicClinicSummary.model_validate(clinic) for clinic in clinics]


@router.get(
    "/clinics/{clinic_id}/professionals",
    response_model=list[PublicProfessionalSummary],
)
def list_public_professionals(
    clinic_id: UUID,
    request: Request,
    db: Session = Depends(get_db),
) -> list[PublicProfessionalSummary]:
    public_rate_limiter.check_request(
        request, "public-professionals", limit=120, window_seconds=900
    )
    clinic = _public_clinic_or_404(db, clinic_id)
    professionals = db.scalars(
        select(Professional)
        .where(
            Professional.clinic_id == clinic.id,
            Professional.is_active.is_(True),
        )
        .order_by(Professional.full_name)
        .limit(100)
    )
    result = []
    for professional in professionals:
        days = list(
            db.scalars(
                select(WorkDay)
                .where(
                    WorkDay.clinic_id == clinic.id,
                    WorkDay.professional_id == professional.id,
                )
                .order_by(WorkDay.weekday)
            )
        )
        result.append(
            PublicProfessionalSummary(
                id=professional.id,
                full_name=professional.full_name,
                work_days=[WorkDayResponse.model_validate(day) for day in days],
            )
        )
    return result


def _published_questionnaire(db: Session, clinic_id: UUID) -> QuestionnaireVersion:
    questionnaire = db.scalar(
        select(QuestionnaireVersion)
        .where(
            QuestionnaireVersion.clinic_id == clinic_id,
            QuestionnaireVersion.is_published.is_(True),
        )
        .order_by(QuestionnaireVersion.version.desc())
    )
    if questionnaire is None:
        raise HTTPException(status_code=404, detail="Ficha da clínica indisponível.")
    return questionnaire


@router.get(
    "/clinics/{clinic_id}/questionnaire",
    response_model=PublicQuestionnaireResponse,
)
def read_public_questionnaire(
    clinic_id: UUID,
    request: Request,
    db: Session = Depends(get_db),
) -> PublicQuestionnaireResponse:
    public_rate_limiter.check_request(
        request, "public-questionnaire", limit=90, window_seconds=900
    )
    clinic = _public_clinic_or_404(db, clinic_id)
    questionnaire = _published_questionnaire(db, clinic_id)
    return PublicQuestionnaireResponse(
        questionnaire_version=questionnaire.version,
        title=questionnaire.title,
        questionnaire_schema=questionnaire.schema_json,
        clinic_date=clinic_today(clinic.timezone_name),
    )


@router.post(
    "/clinics/{clinic_id}/client-registration",
    response_model=PublicBookingFlowResponse,
    status_code=status.HTTP_201_CREATED,
)
def register_public_client(
    clinic_id: UUID,
    payload: PublicClientRegistrationPayload,
    request: Request,
    db: Session = Depends(get_db),
) -> PublicBookingFlowResponse:
    public_rate_limiter.check_request(
        request, f"client-registration:{clinic_id}", limit=8, window_seconds=900
    )
    clinic = _public_clinic_or_404(db, clinic_id)
    if payload.website:
        raise HTTPException(status_code=400, detail="Não foi possível concluir o cadastro.")

    questionnaire = _published_questionnaire(db, clinic.id)
    try:
        today = clinic_today(clinic.timezone_name)
        answers = normalize_personal_answers(payload.answers, clinic_date=today, require_all=True)
        validate_answers(questionnaire.schema_json, answers, require_personal=True)
    except ValueError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    full_name = str(answers.get("nome") or "").strip()
    phone = str(answers.get("telefone") or "").strip()
    if len(full_name) < 2 or len(full_name) > 160 or not phone:
        raise HTTPException(
            status_code=422,
            detail="Informe nome e telefone para criar o cadastro do cliente.",
        )
    phone_digits = _national_phone_digits(phone)
    if len(phone_digits) != 11 or len(phone) > 32:
        raise HTTPException(status_code=422, detail="Informe um telefone válido.")
    public_rate_limiter.check_key(
        "client-registration-phone",
        clinic.id.hex + ":" + hash_token(phone_digits),
        limit=3,
        window_seconds=3600,
    )

    birth_value = answers.get("data_nascimento")
    birth_date = date.fromisoformat(birth_value) if birth_value else None
    cpf_input = str(answers.get("cpf") or "").strip()
    cpf_digits = "".join(character for character in cpf_input if character.isdigit())
    cpf = cpf_input or None

    identity_key = hash_token(full_name.casefold() + ":" + phone_digits)
    if db.bind is not None and db.bind.dialect.name == "postgresql":
        db.execute(
            text("SELECT pg_advisory_xact_lock(hashtext(:identity_key))"),
            {"identity_key": clinic.id.hex + ":" + identity_key},
        )

    if cpf:
        normalized_existing_cpf = func.replace(
            func.replace(
                func.replace(func.replace(Client.cpf, ".", ""), "-", ""),
                "/",
                "",
            ),
            " ",
            "",
        )
        duplicate_cpf = db.scalar(
            select(Client.id).where(
                Client.clinic_id == clinic.id,
                normalized_existing_cpf == cpf_digits,
            )
        )
        if duplicate_cpf is not None:
            raise HTTPException(
                status_code=409,
                detail="Não foi possível concluir com esses dados. Procure a recepção da clínica.",
            )

    same_name = db.execute(
        select(Client.full_name, Client.phone).where(
            Client.clinic_id == clinic.id,
            func.lower(Client.full_name) == full_name.casefold(),
        )
    ).all()
    if any(_national_phone_digits(existing_phone) == phone_digits for _existing_name, existing_phone in same_name):
        raise HTTPException(
            status_code=409,
            detail="Não foi possível concluir com esses dados. Procure a recepção da clínica.",
        )

    profile_values = {
        "email": str(answers.get("email") or "").strip(),
        "address": str(answers.get("endereco") or "").strip(),
        "postal_code": str(answers.get("cep") or "").strip(),
        "city": str(answers.get("cidade") or "").strip(),
    }
    profile_limits = {"email": 320, "address": 240, "postal_code": 16, "city": 120}
    if any(len(profile_values[field]) > limit for field, limit in profile_limits.items()):
        raise HTTPException(status_code=422, detail="Um campo cadastral excede o tamanho permitido.")

    client = Client(
        clinic_id=clinic.id,
        full_name=full_name,
        phone=phone,
        email=profile_values["email"] or None,
        address=profile_values["address"] or None,
        postal_code=profile_values["postal_code"] or None,
        city=profile_values["city"] or None,
        birth_date=birth_date,
        cpf=cpf,
        gender=None,
        is_active=True,
    )
    now = utc_now()
    raw_token = secrets.token_urlsafe(32)
    expires_at = now + BOOKING_TOKEN_TTL
    db.add(client)
    try:
        db.flush()
        anamnesis = Anamnesis(
            clinic_id=clinic.id,
            client_id=client.id,
            questionnaire_version_id=questionnaire.id,
            created_by_user_id=None,
            status="confirmed",
            answers_json=answers,
            confirmed_at=now,
        )
        access = PublicBookingToken(
            clinic_id=clinic.id,
            client_id=client.id,
            token_hash=hash_token(raw_token),
            expires_at=expires_at,
        )
        db.add_all([anamnesis, access])
        db.add(
            AuditEvent(
                clinic_id=clinic.id,
                actor_user_id=None,
                action="public.anamnesis_confirmed",
                object_type="anamnesis",
                object_id=str(anamnesis.id),
                details={
                    "source": "public_anamnesis",
                    "questionnaire_version": questionnaire.version,
                },
            )
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if _integrity_conflict(exc):
            raise HTTPException(
                status_code=409,
                detail="Não foi possível concluir com esses dados. Procure a recepção da clínica.",
            ) from exc
        raise
    return PublicBookingFlowResponse(token=raw_token, expires_at=expires_at)


@router.get(
    "/clinics/{clinic_id}/availability",
    response_model=PublicAvailabilityResponse,
)
def public_availability(
    clinic_id: UUID,
    professional_id: UUID,
    appointment_date: date,
    request: Request,
    duration_minutes: int = Query(default=60, ge=60, le=60),
    context: PublicBookingContext = Depends(get_public_booking_context),
    db: Session = Depends(get_db),
) -> PublicAvailabilityResponse:
    public_rate_limiter.check_request(
        request, "public-availability", limit=90, window_seconds=900
    )
    clinic = _public_clinic_or_404(db, clinic_id)
    if context.access.clinic_id != clinic.id:
        raise HTTPException(status_code=404, detail="Fluxo público indisponível.")
    _validate_public_date(clinic, appointment_date)
    professional = db.scalar(
        select(Professional).where(
            Professional.id == professional_id,
            Professional.clinic_id == clinic.id,
            Professional.is_active.is_(True),
        )
    )
    if professional is None:
        raise HTTPException(status_code=404, detail="Profissional não encontrado.")

    work_day = db.scalar(
        select(WorkDay).where(
            WorkDay.clinic_id == clinic.id,
            WorkDay.professional_id == professional.id,
            WorkDay.weekday == appointment_date.weekday(),
        )
    )
    slots: list[time] = []
    if work_day is not None:
        current = work_day.work_start
        while True:
            local_end = datetime.combine(appointment_date, current) + timedelta(
                minutes=duration_minutes
            )
            end_time = local_end.time()
            if end_time > work_day.work_end:
                break
            in_break = bool(
                work_day.break_start
                and work_day.break_end
                and current < work_day.break_end
                and end_time > work_day.break_start
            )
            if not in_break:
                payload = AppointmentPayload(
                    client_id=context.client.id,
                    professional_id=professional.id,
                    appointment_type="Avaliação",
                    appointment_date=appointment_date,
                    start_time=current,
                    duration_minutes=duration_minutes,
                )
                starts_at, ends_at = _appointment_window(db, clinic.id, payload)
                conflict = db.scalar(
                    select(Appointment.id)
                    .where(
                        Appointment.clinic_id == clinic.id,
                        Appointment.status.in_(("pending", "confirmed")),
                        Appointment.starts_at < ends_at,
                        Appointment.ends_at > starts_at,
                        or_(
                            Appointment.professional_id == professional.id,
                            Appointment.client_id == context.client.id,
                        ),
                    )
                    .limit(1)
                )
                if conflict is None:
                    slots.append(current)
            current = end_time

    return PublicAvailabilityResponse(
        clinic_id=clinic.id,
        professional_id=professional.id,
        appointment_date=appointment_date,
        timezone_name=clinic.timezone_name,
        duration_minutes=duration_minutes,
        slots=slots,
    )


@router.post(
    "/clinics/{clinic_id}/appointments",
    response_model=AppointmentResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_public_appointment(
    clinic_id: UUID,
    payload: PublicAppointmentPayload,
    request: Request,
    context: PublicBookingContext = Depends(get_locked_public_booking_context),
    db: Session = Depends(get_db),
) -> AppointmentResponse:
    public_rate_limiter.check_request(
        request, "public-appointment", limit=12, window_seconds=900
    )
    if payload.website:
        raise HTTPException(status_code=400, detail="Não foi possível registrar o agendamento.")
    clinic = _public_clinic_or_404(db, clinic_id)
    if context.access.clinic_id != clinic.id:
        raise HTTPException(status_code=404, detail="Fluxo público indisponível.")
    _validate_public_date(clinic, payload.appointment_date)
    professional = db.scalar(
        select(Professional).where(
            Professional.id == payload.professional_id,
            Professional.clinic_id == clinic.id,
            Professional.is_active.is_(True),
        )
    )
    if professional is None:
        raise HTTPException(status_code=404, detail="Profissional não encontrado.")

    appointment_payload = AppointmentPayload(
        client_id=context.client.id,
        professional_id=professional.id,
        appointment_type="Avaliação",
        appointment_date=payload.appointment_date,
        start_time=payload.start_time,
        duration_minutes=payload.duration_minutes,
    )
    starts_at, ends_at = _appointment_window(db, clinic.id, appointment_payload)
    conflict = db.scalar(
        select(Appointment.id)
        .where(
            Appointment.clinic_id == clinic.id,
            Appointment.status.in_(("pending", "confirmed")),
            Appointment.starts_at < ends_at,
            Appointment.ends_at > starts_at,
            or_(
                Appointment.professional_id == professional.id,
                Appointment.client_id == context.client.id,
            ),
        )
        .limit(1)
    )
    if conflict is not None:
        raise HTTPException(status_code=409, detail="Horário indisponível. Escolha outro horário.")

    appointment = Appointment(
        clinic_id=clinic.id,
        client_id=context.client.id,
        professional_id=professional.id,
        appointment_type="Avaliação",
        starts_at=starts_at,
        ends_at=ends_at,
        status="confirmed",
    )
    db.add(appointment)
    try:
        db.flush()
        now = utc_now()
        context.access.consumed_at = now
        db.add(
            AuditEvent(
                clinic_id=clinic.id,
                actor_user_id=None,
                action="public.appointment_created",
                object_type="appointment",
                object_id=str(appointment.id),
                details={"status": appointment.status, "source": "public_booking"},
            )
        )
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if _integrity_conflict(exc):
            raise HTTPException(
                status_code=409,
                detail="Horário indisponível. Escolha outro horário.",
            ) from exc
        raise
    db.refresh(appointment)
    return _appointment_response(db, appointment)

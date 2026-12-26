import re
from datetime import date, datetime, time, timedelta, timezone
from uuid import UUID
from zoneinfo import ZoneInfo, ZoneInfoNotFoundError

from fastapi import APIRouter, Depends, HTTPException, Query, Response, status
from sqlalchemy import func, or_, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.accounts import (
    TEMPORARY_PASSWORD_TTL,
    generate_temporary_password,
    send_temporary_access_email,
)
from app.database import get_db
from app.dependencies import Identity, get_identity, require_permission
from app.models import (
    Anamnesis,
    Appointment,
    AuditEvent,
    AuthSession,
    Client,
    ClientAccount,
    Clinic,
    ClinicMembership,
    Professional,
    QuestionnaireVersion,
    User,
    WorkDay,
    utc_now,
)
from app.permissions import effective_permissions
from app.schemas import (
    AnamnesisDetail,
    AnamnesisSummary,
    AppointmentPayload,
    AppointmentResponse,
    ClientPayload,
    ClientResponse,
    ProfessionalPayload,
    ProfessionalResponse,
    WorkDayPayload,
    WorkDayResponse,
)
from app.security import hash_password

router = APIRouter(prefix="/api/v1/clinics/{clinic_id}", tags=["clinic operations"])


def _audit(db, clinic_id, identity, action, kind, obj=None, details=None):
    db.add(
        AuditEvent(
            clinic_id=clinic_id,
            actor_user_id=identity.user.id,
            action=action,
            object_type=kind,
            object_id=str(obj) if obj else None,
            details=details or {},
        )
    )


def _client_or_404(db: Session, clinic_id: UUID, client_id: UUID) -> Client:
    value = db.scalar(
        select(Client).where(Client.id == client_id, Client.clinic_id == clinic_id)
    )
    if value is None:
        raise HTTPException(status_code=404, detail="Cliente não encontrado.")
    return value


def _professional_or_404(db: Session, clinic_id: UUID, professional_id: UUID) -> Professional:
    value = db.scalar(
        select(Professional).where(
            Professional.id == professional_id,
            Professional.clinic_id == clinic_id,
        )
    )
    if value is None:
        raise HTTPException(status_code=404, detail="Profissional não encontrado.")
    return value


def _professional_response(
    db: Session, professional: Professional, *, include_work_days: bool
) -> ProfessionalResponse:
    days = list(
        db.scalars(
            select(WorkDay)
            .where(
                WorkDay.clinic_id == professional.clinic_id,
                WorkDay.professional_id == professional.id,
            )
            .order_by(WorkDay.weekday)
        )
    ) if include_work_days else []
    return ProfessionalResponse(
        id=professional.id,
        full_name=professional.full_name,
        phone=professional.phone,
        specialty=professional.specialty,
        registration=professional.registration,
        is_active=professional.is_active,
        work_days=[WorkDayResponse.model_validate(day) for day in days],
    )


def _replace_work_days(db, clinic_id, professional_id, values):
    db.query(WorkDay).filter(
        WorkDay.clinic_id == clinic_id,
        WorkDay.professional_id == professional_id,
    ).delete(synchronize_session=False)
    db.add_all(
        [
            WorkDay(
                clinic_id=clinic_id,
                professional_id=professional_id,
                weekday=day.weekday,
                work_start=day.work_start,
                work_end=day.work_end,
                break_start=day.break_start,
                break_end=day.break_end,
            )
            for day in values
        ]
    )


def _integrity_conflict(exc: IntegrityError) -> bool:
    original = getattr(exc, "orig", None)
    return (
        getattr(original, "sqlstate", None) in {"23P01", "23505", "23503"}
        or getattr(original, "pgcode", None) in {"23P01", "23505", "23503"}
        or any(word in str(original).lower() for word in ("constraint", "unique", "foreign key", "exclusion"))
    )


@router.get("/clients", response_model=list[ClientResponse])
def list_clients(
    clinic_id: UUID,
    include_inactive: bool = False,
    search: str | None = Query(default=None, max_length=160),
    identity: Identity = Depends(get_identity),
    membership: ClinicMembership = Depends(require_permission("clients", "view")),
    db: Session = Depends(get_db),
) -> list[Client]:
    query = select(Client).where(Client.clinic_id == clinic_id)
    if not include_inactive:
        query = query.where(Client.is_active.is_(True))
    term = (search or "").strip()
    if term:
        pattern = f"%{term}%"
        digits = re.sub(r"\D", "", term)
        if digits.startswith("55") and len(digits) == 13:
            digits = digits[2:]
        normalized_cpf = func.replace(func.replace(func.replace(Client.cpf, ".", ""), "-", ""), " ", "")
        normalized_phone = Client.phone
        for separator in ("+", "(", ")", "-", ".", " "):
            normalized_phone = func.replace(normalized_phone, separator, "")
        matches = [Client.full_name.ilike(pattern), Client.cpf.ilike(pattern), Client.phone.ilike(pattern)]
        if digits:
            matches.extend(
                [normalized_cpf.ilike(f"%{digits}%"), normalized_phone.ilike(f"%{digits}%")]
            )
        query = query.where(or_(*matches))
    values = list(db.scalars(query.order_by(Client.full_name).limit(500)))
    _audit(
        db,
        clinic_id,
        identity,
        "client.list",
        "client",
        details={"count": len(values), "role": membership.role, "search_used": bool(term)},
    )
    db.commit()
    return values


@router.post("/clients", response_model=ClientResponse, status_code=status.HTTP_201_CREATED)
def create_client(
    clinic_id: UUID,
    payload: ClientPayload,
    identity: Identity = Depends(get_identity),
    db: Session = Depends(get_db),
    _membership: ClinicMembership = Depends(require_permission("clients", "create")),
) -> ClientResponse:
    value = Client(clinic_id=clinic_id, **payload.model_dump())
    db.add(value)
    try:
        db.flush()
        existing_user = db.scalar(
            select(User).where(User.email == payload.email).with_for_update()
        )
        temporary_password: str | None = None
        delivery_status = "pending"
        if existing_user is not None:
            raise HTTPException(
                status_code=409,
                detail="Este e-mail já pertence a uma conta. A vinculação exige confirmação do titular.",
            )
        else:
            temporary_password = generate_temporary_password()
            account_user = User(
                email=payload.email,
                full_name=payload.full_name,
                password_hash=hash_password(temporary_password),
                is_active=True,
                must_change_password=True,
                temporary_password_expires_at=utc_now() + TEMPORARY_PASSWORD_TTL,
            )
            db.add(account_user)
            db.flush()
        account = ClientAccount(
            clinic_id=clinic_id,
            client_id=value.id,
            user_id=account_user.id,
            credential_delivery_status=delivery_status,
            email_verified_at=None,
        )
        db.add(account)
        db.flush()
        _audit(db, clinic_id, identity, "client.created", "client", value.id)
        _audit(
            db,
            clinic_id,
            identity,
            "client.account_created",
            "client_account",
            account.id,
            {"delivery_status": delivery_status},
        )
        db.commit()
    except HTTPException:
        db.rollback()
        raise
    except IntegrityError as exc:
        db.rollback()
        if _integrity_conflict(exc):
            raise HTTPException(status_code=409, detail="Cadastro incompatível com um registro existente.") from exc
        raise
    if temporary_password is not None:
        delivered = send_temporary_access_email(
            payload.email,
            temporary_password,
            account_type="individual de cliente",
        )
        account.credential_delivery_status = "sent" if delivered else "failed"
        account.credential_sent_at = utc_now() if delivered else None
        _audit(
            db,
            clinic_id,
            identity,
            "client.account_credential_delivery",
            "client_account",
            account.id,
            {"status": account.credential_delivery_status},
        )
        db.commit()
    db.refresh(value)
    return {
        **ClientResponse.model_validate(value).model_dump(mode="json"),
        "account_delivery_status": account.credential_delivery_status,
        "account_link_status": "linked",
    }


@router.put("/clients/{client_id}", response_model=ClientResponse)
def update_client(
    clinic_id: UUID,
    client_id: UUID,
    payload: ClientPayload,
    identity: Identity = Depends(get_identity),
    db: Session = Depends(get_db),
    _membership: ClinicMembership = Depends(require_permission("clients", "update")),
) -> ClientResponse:
    value = _client_or_404(db, clinic_id, client_id)
    if value.is_active != payload.is_active and "deactivate" not in effective_permissions(
        db, clinic_id, _membership.role
    ).get("clients", ()):
        raise HTTPException(status_code=403, detail="Permissão insuficiente para alterar a situação do cliente.")
    account = db.scalar(
        select(ClientAccount).where(
            ClientAccount.clinic_id == clinic_id,
            ClientAccount.client_id == client_id,
        )
    )
    linked_user = db.get(User, account.user_id) if account else None
    if linked_user is not None and payload.email != linked_user.email:
        raise HTTPException(
            status_code=409,
            detail="O e-mail de acesso só pode ser alterado após confirmação pelo novo endereço.",
        )
    was_active = value.is_active
    for key, field_value in payload.model_dump().items():
        setattr(value, key, field_value)
    temporary_password: str | None = None
    account_delivery_status = account.credential_delivery_status if account else None
    account_link_status = "linked" if account else "not_provisioned"
    try:
        if linked_user is not None:
            linked_user.full_name = payload.full_name
        elif account is None:
            existing_user = db.scalar(
                select(User).where(User.email == payload.email).with_for_update()
            )
            if existing_user is None:
                temporary_password = generate_temporary_password()
                account_user = User(
                    email=payload.email,
                    full_name=payload.full_name,
                    password_hash=hash_password(temporary_password),
                    is_active=True,
                    must_change_password=True,
                    temporary_password_expires_at=utc_now() + TEMPORARY_PASSWORD_TTL,
                )
                db.add(account_user)
                db.flush()
                account = ClientAccount(
                    clinic_id=clinic_id,
                    client_id=value.id,
                    user_id=account_user.id,
                    credential_delivery_status="pending",
                )
                db.add(account)
                db.flush()
                account_delivery_status = account.credential_delivery_status
                account_link_status = "linked"
                _audit(
                    db,
                    clinic_id,
                    identity,
                    "client.account_created",
                    "client_account",
                    account.id,
                    {"delivery_status": account_delivery_status},
                )
            else:
                account_link_status = "confirmation_required"
        if was_active and not value.is_active and linked_user is not None:
            db.execute(
                update(AuthSession)
                .where(AuthSession.user_id == linked_user.id, AuthSession.revoked_at.is_(None))
                .values(revoked_at=utc_now())
            )
        _audit(db, clinic_id, identity, "client.updated", "client", value.id)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if _integrity_conflict(exc):
            raise HTTPException(status_code=409, detail="Cadastro incompatível com um registro existente.") from exc
        raise
    if temporary_password is not None and account is not None:
        delivered = send_temporary_access_email(
            payload.email,
            temporary_password,
            account_type="individual de cliente",
        )
        account.credential_delivery_status = "sent" if delivered else "failed"
        account.credential_sent_at = utc_now() if delivered else None
        account_delivery_status = account.credential_delivery_status
        _audit(
            db,
            clinic_id,
            identity,
            "client.account_credential_delivery",
            "client_account",
            account.id,
            {"status": account_delivery_status},
        )
        db.commit()
    db.refresh(value)
    return {
        **ClientResponse.model_validate(value).model_dump(mode="json"),
        "account_delivery_status": account_delivery_status,
        "account_link_status": account_link_status,
    }


@router.delete("/clients/{client_id}", status_code=status.HTTP_204_NO_CONTENT)
def deactivate_client(
    clinic_id: UUID,
    client_id: UUID,
    identity: Identity = Depends(get_identity),
    db: Session = Depends(get_db),
    _membership: ClinicMembership = Depends(require_permission("clients", "deactivate")),
) -> Response:
    value = _client_or_404(db, clinic_id, client_id)
    if value.is_active:
        value.is_active = False
        account = db.scalar(
            select(ClientAccount).where(
                ClientAccount.clinic_id == clinic_id,
                ClientAccount.client_id == client_id,
            )
        )
        if account is not None:
            db.execute(
                update(AuthSession)
                .where(AuthSession.user_id == account.user_id, AuthSession.revoked_at.is_(None))
                .values(revoked_at=utc_now())
            )
        _audit(db, clinic_id, identity, "client.deactivated", "client", value.id)
        db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/professionals", response_model=list[ProfessionalResponse])
def list_professionals(
    clinic_id: UUID,
    include_inactive: bool = False,
    identity: Identity = Depends(get_identity),
    membership: ClinicMembership = Depends(require_permission("professionals", "view")),
    db: Session = Depends(get_db),
) -> list[ProfessionalResponse]:
    query = select(Professional).where(Professional.clinic_id == clinic_id)
    if not include_inactive:
        query = query.where(Professional.is_active.is_(True))
    if membership.role == "professional":
        query = query.where(Professional.user_id == identity.user.id)
    rows = list(db.scalars(query.order_by(Professional.full_name).limit(500)))
    can_view_days = "view" in effective_permissions(db, clinic_id, membership.role, membership.profile_code).get("work_days", ())
    return [_professional_response(db, row, include_work_days=can_view_days) for row in rows]


@router.post("/professionals", response_model=ProfessionalResponse, status_code=status.HTTP_201_CREATED)
def create_professional(
    clinic_id: UUID,
    payload: ProfessionalPayload,
    identity: Identity = Depends(get_identity),
    db: Session = Depends(get_db),
    _membership: ClinicMembership = Depends(require_permission("professionals", "create")),
) -> ProfessionalResponse:
    days_permissions = effective_permissions(db, clinic_id, _membership.role, _membership.profile_code).get("work_days", ())
    if payload.work_days and "update" not in days_permissions:
        raise HTTPException(status_code=403, detail="Permissão insuficiente para alterar o expediente.")
    value = Professional(
        clinic_id=clinic_id,
        full_name=payload.full_name,
        phone=payload.phone,
        specialty=payload.specialty,
        registration=payload.registration,
        is_active=payload.is_active,
    )
    db.add(value)
    try:
        db.flush()
        _replace_work_days(db, clinic_id, value.id, payload.work_days)
        _audit(db, clinic_id, identity, "professional.created", "professional", value.id)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if _integrity_conflict(exc):
            raise HTTPException(status_code=409, detail="Expediente de trabalho incompatível.") from exc
        raise
    db.refresh(value)
    return _professional_response(db, value, include_work_days="view" in days_permissions)


@router.put("/professionals/{professional_id}", response_model=ProfessionalResponse)
def update_professional(
    clinic_id: UUID,
    professional_id: UUID,
    payload: ProfessionalPayload,
    identity: Identity = Depends(get_identity),
    db: Session = Depends(get_db),
    _membership: ClinicMembership = Depends(require_permission("professionals", "update")),
) -> ProfessionalResponse:
    value = _professional_or_404(db, clinic_id, professional_id)
    permissions = effective_permissions(db, clinic_id, _membership.role, _membership.profile_code)
    days_permissions = permissions.get("work_days", ())
    if "work_days" in payload.model_fields_set and "update" not in days_permissions:
        raise HTTPException(status_code=403, detail="Permissão insuficiente para alterar o expediente.")
    if value.is_active != payload.is_active and "deactivate" not in permissions.get("professionals", ()):
        raise HTTPException(status_code=403, detail="Permissão insuficiente para alterar a situação do profissional.")
    value.full_name = payload.full_name
    value.phone = payload.phone
    value.specialty = payload.specialty
    value.registration = payload.registration
    value.is_active = payload.is_active
    if "work_days" in payload.model_fields_set:
        _replace_work_days(db, clinic_id, value.id, payload.work_days)
    try:
        _audit(db, clinic_id, identity, "professional.updated", "professional", value.id)
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if _integrity_conflict(exc):
            raise HTTPException(status_code=409, detail="Expediente de trabalho incompatível.") from exc
        raise
    db.refresh(value)
    return _professional_response(db, value, include_work_days="view" in days_permissions)


@router.delete("/professionals/{professional_id}", status_code=status.HTTP_204_NO_CONTENT)
def deactivate_professional(
    clinic_id: UUID,
    professional_id: UUID,
    identity: Identity = Depends(get_identity),
    db: Session = Depends(get_db),
    _membership: ClinicMembership = Depends(require_permission("professionals", "deactivate")),
) -> Response:
    value = _professional_or_404(db, clinic_id, professional_id)
    if value.is_active:
        value.is_active = False
        _audit(db, clinic_id, identity, "professional.deactivated", "professional", value.id)
        db.commit()
    return Response(status_code=status.HTTP_204_NO_CONTENT)


@router.get("/professionals/{professional_id}/work-days", response_model=list[WorkDayResponse])
def get_work_days(
    clinic_id: UUID,
    professional_id: UUID,
    identity: Identity = Depends(get_identity),
    membership: ClinicMembership = Depends(require_permission("work_days", "view")),
    db: Session = Depends(get_db),
) -> list[WorkDay]:
    professional = _professional_or_404(db, clinic_id, professional_id)
    if membership.role == "professional" and professional.user_id != identity.user.id:
        raise HTTPException(status_code=403, detail="Sem autorização para este expediente.")
    return list(db.scalars(select(WorkDay).where(
        WorkDay.clinic_id == clinic_id,
        WorkDay.professional_id == professional_id,
    ).order_by(WorkDay.weekday)))


@router.put("/professionals/{professional_id}/work-days", response_model=list[WorkDayResponse])
def replace_work_days(
    clinic_id: UUID,
    professional_id: UUID,
    payload: list[WorkDayPayload],
    identity: Identity = Depends(get_identity),
    db: Session = Depends(get_db),
    _membership: ClinicMembership = Depends(require_permission("work_days", "update")),
) -> list[WorkDay]:
    _professional_or_404(db, clinic_id, professional_id)
    if len({item.weekday for item in payload}) != len(payload):
        raise HTTPException(status_code=422, detail="Há mais de um expediente para o mesmo dia.")
    _replace_work_days(db, clinic_id, professional_id, payload)
    _audit(db, clinic_id, identity, "professional.work_days_updated", "professional", professional_id, {"count": len(payload)})
    db.commit()
    return list(db.scalars(select(WorkDay).where(
        WorkDay.clinic_id == clinic_id,
        WorkDay.professional_id == professional_id,
    ).order_by(WorkDay.weekday)))


def _appointment_response(db: Session, item: Appointment) -> AppointmentResponse:
    client = db.get(Client, item.client_id)
    professional = db.get(Professional, item.professional_id)
    return AppointmentResponse(
        id=item.id,
        client_id=item.client_id,
        client_name=client.full_name if client else "",
        client_phone=client.phone if client else None,
        professional_id=item.professional_id,
        professional_name=professional.full_name if professional else "",
        appointment_type=item.appointment_type,
        starts_at=item.starts_at,
        ends_at=item.ends_at,
        status=item.status,
    )


def _appointment_window(db: Session, clinic_id: UUID, payload: AppointmentPayload):
    clinic = db.get(Clinic, clinic_id)
    if clinic is None:
        raise HTTPException(status_code=404, detail="Clínica não encontrada.")
    try:
        zone = ZoneInfo(clinic.timezone_name)
    except ZoneInfoNotFoundError as exc:
        raise HTTPException(status_code=503, detail="Fuso horário da clínica inválido.") from exc
    starts_local = datetime.combine(payload.appointment_date, payload.start_time, tzinfo=zone)
    ends_local = starts_local + timedelta(minutes=payload.duration_minutes)
    if ends_local.date() != payload.appointment_date:
        raise HTTPException(status_code=422, detail="A consulta deve terminar no mesmo dia.")
    work_day = db.scalar(select(WorkDay).where(
        WorkDay.clinic_id == clinic_id,
        WorkDay.professional_id == payload.professional_id,
        WorkDay.weekday == payload.appointment_date.weekday(),
    ))
    if work_day is None:
        raise HTTPException(status_code=422, detail="Profissional sem expediente nesta data.")
    ends_time = ends_local.timetz().replace(tzinfo=None)
    if payload.start_time < work_day.work_start or ends_time > work_day.work_end:
        raise HTTPException(status_code=422, detail="Horário fora do expediente.")
    if (work_day.break_start and work_day.break_end
            and payload.start_time < work_day.break_end and ends_time > work_day.break_start):
        raise HTTPException(status_code=422, detail="Horário dentro do intervalo.")
    return starts_local.astimezone(timezone.utc), ends_local.astimezone(timezone.utc)


def _professional_for_identity(db: Session, clinic_id: UUID, identity: Identity):
    return db.scalar(select(Professional).where(
        Professional.clinic_id == clinic_id,
        Professional.user_id == identity.user.id,
    ))


@router.get("/appointments", response_model=list[AppointmentResponse])
def list_appointments(
    clinic_id: UUID,
    from_date: date | None = None,
    to_date: date | None = None,
    identity: Identity = Depends(get_identity),
    membership: ClinicMembership = Depends(require_permission("appointments", "view")),
    db: Session = Depends(get_db),
) -> list[AppointmentResponse]:
    clinic = db.get(Clinic, clinic_id)
    if clinic is None:
        raise HTTPException(status_code=404, detail="Clínica não encontrada.")
    try:
        zone = ZoneInfo(clinic.timezone_name)
    except ZoneInfoNotFoundError as exc:
        raise HTTPException(status_code=503, detail="Fuso horário da clínica inválido.") from exc
    query = select(Appointment).where(Appointment.clinic_id == clinic_id).order_by(Appointment.starts_at).limit(500)
    if from_date:
        bound = datetime.combine(from_date, time.min, tzinfo=zone).astimezone(timezone.utc)
        query = query.where(Appointment.starts_at >= bound)
    if to_date:
        bound = datetime.combine(to_date + timedelta(days=1), time.min, tzinfo=zone).astimezone(timezone.utc)
        query = query.where(Appointment.starts_at < bound)
    if membership.role == "professional":
        profile = _professional_for_identity(db, clinic_id, identity)
        if profile is None:
            return []
        query = query.where(Appointment.professional_id == profile.id)
    return [_appointment_response(db, item) for item in db.scalars(query)]


@router.post("/appointments", response_model=AppointmentResponse, status_code=status.HTTP_201_CREATED)
def create_appointment(
    clinic_id: UUID,
    payload: AppointmentPayload,
    identity: Identity = Depends(get_identity),
    membership: ClinicMembership = Depends(require_permission("appointments", "create")),
    db: Session = Depends(get_db),
) -> AppointmentResponse:
    if membership.role == "professional":
        profile = _professional_for_identity(db, clinic_id, identity)
        if profile is None or profile.id != payload.professional_id:
            raise HTTPException(status_code=403, detail="Profissional sem autorização para esta agenda.")
    client = db.scalar(select(Client).where(
        Client.id == payload.client_id,
        Client.clinic_id == clinic_id,
        Client.is_active.is_(True),
    ))
    professional = db.scalar(select(Professional).where(
        Professional.id == payload.professional_id,
        Professional.clinic_id == clinic_id,
        Professional.is_active.is_(True),
    ))
    if client is None or professional is None:
        raise HTTPException(status_code=404, detail="Cliente ou profissional não encontrado.")
    starts_at, ends_at = _appointment_window(db, clinic_id, payload)
    conflict = db.scalar(select(Appointment.id).where(
        Appointment.clinic_id == clinic_id,
        Appointment.status.in_(("pending", "confirmed")),
        Appointment.starts_at < ends_at,
        Appointment.ends_at > starts_at,
        or_(Appointment.professional_id == professional.id, Appointment.client_id == client.id),
    ).limit(1))
    if conflict is not None:
        raise HTTPException(status_code=409, detail="Horário indisponível. Escolha outro horário.")
    item = Appointment(
        clinic_id=clinic_id,
        client_id=client.id,
        professional_id=professional.id,
        appointment_type=payload.appointment_type,
        starts_at=starts_at,
        ends_at=ends_at,
        status="pending",
    )
    db.add(item)
    try:
        db.flush()
        _audit(db, clinic_id, identity, "appointment.created", "appointment", item.id, {"status": item.status})
        db.commit()
    except IntegrityError as exc:
        db.rollback()
        if _integrity_conflict(exc):
            raise HTTPException(status_code=409, detail="Horário indisponível. Escolha outro horário.") from exc
        raise
    db.refresh(item)
    return _appointment_response(db, item)


@router.post("/appointments/{appointment_id}/cancel", response_model=AppointmentResponse)
def cancel_appointment(
    clinic_id: UUID,
    appointment_id: UUID,
    identity: Identity = Depends(get_identity),
    membership: ClinicMembership = Depends(require_permission("appointments", "deactivate")),
    db: Session = Depends(get_db),
) -> AppointmentResponse:
    item = db.scalar(select(Appointment).where(
        Appointment.id == appointment_id,
        Appointment.clinic_id == clinic_id,
    ).with_for_update())
    if item is None:
        raise HTTPException(status_code=404, detail="Agendamento não encontrado.")
    if membership.role == "professional":
        profile = _professional_for_identity(db, clinic_id, identity)
        if profile is None or item.professional_id != profile.id:
            raise HTTPException(status_code=403, detail="Sem autorização para este agendamento.")
    if item.status != "cancelled":
        item.status = "cancelled"
        _audit(db, clinic_id, identity, "appointment.cancelled", "appointment", item.id)
        db.commit()
    return _appointment_response(db, item)


@router.get("/anamneses", response_model=list[AnamnesisSummary])
@router.get("/clients/{client_id}/anamneses", response_model=list[AnamnesisSummary])
def list_anamneses(
    clinic_id: UUID,
    identity: Identity = Depends(get_identity),
    _membership: ClinicMembership = Depends(require_permission("anamneses", "view")),
    db: Session = Depends(get_db),
    client_id: UUID | None = None,
) -> list[AnamnesisSummary]:
    if client_id is not None and db.scalar(
        select(Client.id).where(Client.id == client_id, Client.clinic_id == clinic_id)
    ) is None:
        raise HTTPException(status_code=404, detail="Cliente não encontrado.")
    query = (select(Anamnesis, Client.full_name, QuestionnaireVersion.version)
        .join(Client, (Client.id == Anamnesis.client_id) & (Client.clinic_id == clinic_id))
        .join(QuestionnaireVersion, QuestionnaireVersion.id == Anamnesis.questionnaire_version_id)
        .where(Anamnesis.clinic_id == clinic_id)
        .order_by(Anamnesis.created_at.desc(), Anamnesis.id.desc()))
    query = query.where(Anamnesis.client_id == client_id) if client_id is not None else query.limit(500)
    rows = db.execute(query).all()
    _audit(db, clinic_id, identity, "anamnesis.list", "anamnesis", details={"count": len(rows)})
    db.commit()
    return [AnamnesisSummary(
        id=item.id,
        client_id=item.client_id,
        client_name=name,
        status=item.status,
        questionnaire_version=version,
        created_at=item.created_at,
        confirmed_at=item.confirmed_at,
    ) for item, name, version in rows]


@router.get("/anamneses/{anamnesis_id}", response_model=AnamnesisDetail)
@router.get("/clients/{client_id}/anamneses/{anamnesis_id}", response_model=AnamnesisDetail)
def read_anamnesis(
    clinic_id: UUID,
    anamnesis_id: UUID,
    identity: Identity = Depends(get_identity),
    db: Session = Depends(get_db),
    _membership: ClinicMembership = Depends(require_permission("anamneses", "view")),
    client_id: UUID | None = None,
) -> AnamnesisDetail:
    query = (select(Anamnesis, Client.full_name, QuestionnaireVersion)
        .join(Client, (Client.id == Anamnesis.client_id) & (Client.clinic_id == clinic_id))
        .join(QuestionnaireVersion, QuestionnaireVersion.id == Anamnesis.questionnaire_version_id)
        .where(Anamnesis.id == anamnesis_id, Anamnesis.clinic_id == clinic_id))
    if client_id is not None:
        query = query.where(Anamnesis.client_id == client_id)
    row = db.execute(query).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Ficha não encontrada.")
    item, name, questionnaire = row
    _audit(db, clinic_id, identity, "anamnesis.read", "anamnesis", item.id, {"questionnaire_version": questionnaire.version})
    db.commit()
    return AnamnesisDetail(
        id=item.id,
        client_id=item.client_id,
        client_name=name,
        status=item.status,
        questionnaire_version=questionnaire.version,
        created_at=item.created_at,
        confirmed_at=item.confirmed_at,
        questionnaire_schema=questionnaire.schema_json,
        answers=item.answers_json,
    )


from __future__ import annotations

from uuid import UUID

from fastapi import APIRouter, Depends, HTTPException, Query, status
from sqlalchemy import func, or_, select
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
    Client,
    ClientAccount,
    Clinic,
    ClinicMembership,
    ClinicPermission,
    ClinicProfile,
    Professional,
    QuestionnaireVersion,
    User,
    utc_now,
)
from app.permissions import (
    PROFILE_DEFAULTS,
    PROFILE_ROLE,
    RESOURCE_ACCESS,
    ROLE_PROFILE,
    baseline_permissions,
    effective_permissions,
    revoke_user_sessions,
)
from app.schemas import (
    ClientPortalAnamnesisDetail,
    ClientPortalAnamnesisSummary,
    ClientPortalAppointment,
    ClientPortalProfile,
    ClinicProfileCreate,
    ClinicProfilePayload,
    ClinicProfileResponse,
    CollaboratorPayload,
    CollaboratorResponse,
    ProfilePermissionResponse,
)
from app.security import hash_password

router = APIRouter(prefix="/api/v1/clinics/{clinic_id}", tags=["access management"])
MASTER_ROLES = ("owner", "admin")


def _audit(
    db: Session,
    clinic_id: UUID,
    actor_user_id: UUID | None,
    action: str,
    object_type: str,
    object_id: UUID | str | None = None,
    details: dict | None = None,
) -> None:
    db.add(
        AuditEvent(
            clinic_id=clinic_id,
            actor_user_id=actor_user_id,
            action=action,
            object_type=object_type,
            object_id=str(object_id) if object_id else None,
            details=details or {},
        )
    )


def _response(membership: ClinicMembership, user: User) -> CollaboratorResponse:
    return CollaboratorResponse(
        user_id=user.id,
        full_name=user.full_name,
        email=user.email,
        role=membership.role,
        profile_code=membership.profile_code or ROLE_PROFILE[membership.role],
        is_active=membership.is_active and user.is_active,
        credential_delivery_status=membership.credential_delivery_status,
        created_at=membership.created_at,
    )


def _assigned_profile(
    db: Session, clinic_id: UUID, role: str, code: str | None, *, current_code: str | None = None,
) -> str | None:
    if code is None or code == ROLE_PROFILE[role]:
        return None
    profile = db.get(ClinicProfile, (clinic_id, code))
    if ROLE_PROFILE[role] != "attendant" or profile is None or profile.base_code != "attendant" or code in PROFILE_DEFAULTS:
        raise HTTPException(status_code=422, detail="Perfil incompatível com o vínculo da clínica.")
    if not profile.is_active and code != current_code:
        raise HTTPException(status_code=422, detail="O perfil operacional está inativo.")
    return code


def _check_operational_scope(
    db: Session, clinic_id: UUID, manager: ClinicMembership, role: str, profile: str | None,
) -> None:
    if manager.role != "attendant":
        return
    manager_permissions = effective_permissions(db, clinic_id, manager.role, manager.profile_code)
    target_permissions = effective_permissions(db, clinic_id, role, profile)
    if any(set(actions) - set(manager_permissions.get(resource, ())) for resource, actions in target_permissions.items()):
        raise HTTPException(status_code=403, detail="O colaborador está fora do nível permitido para este Atendente.")


def _membership_for_update(db: Session, clinic_id: UUID, user_id: UUID) -> ClinicMembership:
    value = db.scalar(
        select(ClinicMembership)
        .where(
            ClinicMembership.clinic_id == clinic_id,
            ClinicMembership.user_id == user_id,
        )
        .with_for_update()
    )
    if value is None:
        raise HTTPException(status_code=404, detail="Colaborador não encontrado.")
    return value


def _protect_last_master(
    db: Session,
    clinic_id: UUID,
    membership: ClinicMembership,
    new_role: str | None = None,
) -> None:
    loses_master_access = membership.is_active and membership.role in MASTER_ROLES and (
        new_role is None or new_role not in MASTER_ROLES
    )
    if not loses_master_access:
        return
    active_masters = db.scalar(
        select(func.count())
        .select_from(ClinicMembership)
        .where(
            ClinicMembership.clinic_id == clinic_id,
            ClinicMembership.is_active.is_(True),
            ClinicMembership.role.in_(MASTER_ROLES),
            User.is_active.is_(True),
        )
        .join(User, User.id == ClinicMembership.user_id)
    ) or 0
    if active_masters <= 1:
        raise HTTPException(
            status_code=409,
            detail="A clínica precisa manter pelo menos um Master ativo.",
        )


@router.get("/collaborators", response_model=list[CollaboratorResponse])
def list_collaborators(
    clinic_id: UUID,
    search: str | None = Query(default=None, max_length=160),
    include_inactive: bool = False,
    identity: Identity = Depends(get_identity),
    db: Session = Depends(get_db),
    _manager: ClinicMembership = Depends(require_permission("collaborators", "view")),
) -> list[CollaboratorResponse]:
    query = (
        select(ClinicMembership, User)
        .join(User, User.id == ClinicMembership.user_id)
        .where(ClinicMembership.clinic_id == clinic_id)
    )
    if _manager.role == "attendant":
        query = query.where(ClinicMembership.role.in_(("attendant", "professional")))
    if not include_inactive:
        query = query.where(ClinicMembership.is_active.is_(True), User.is_active.is_(True))
    term = (search or "").strip()
    if term:
        query = query.where(or_(User.full_name.ilike(f"%{term}%"), User.email.ilike(f"%{term}%")))
    rows = db.execute(query.order_by(User.full_name).limit(500)).all()
    _audit(
        db,
        clinic_id,
        identity.user.id,
        "collaborator.list",
        "membership",
        details={"count": len(rows), "search_used": bool(term), "include_inactive": include_inactive},
    )
    db.commit()
    return [_response(membership, user) for membership, user in rows]


@router.post(
    "/collaborators",
    response_model=CollaboratorResponse,
    status_code=status.HTTP_201_CREATED,
)
def create_collaborator(
    clinic_id: UUID,
    payload: CollaboratorPayload,
    identity: Identity = Depends(get_identity),
    db: Session = Depends(get_db),
    manager: ClinicMembership = Depends(require_permission("collaborators", "create", lock_clinic=True)),
) -> CollaboratorResponse:
    if payload.role in MASTER_ROLES and manager.role != "owner":
        raise HTTPException(status_code=403, detail="Somente um Master Owner pode conceder perfil Master.")
    profile = _assigned_profile(db, clinic_id, payload.role, payload.profile_code)
    _check_operational_scope(db, clinic_id, manager, payload.role, profile)
    existing_user = db.scalar(select(User).where(User.email == payload.email).with_for_update())
    if existing_user is not None:
        existing_membership = db.scalar(
            select(ClinicMembership).where(
                ClinicMembership.clinic_id == clinic_id,
                ClinicMembership.user_id == existing_user.id,
            )
        )
        if existing_membership is not None:
            raise HTTPException(status_code=409, detail="Este e-mail já está vinculado à equipe da clínica.")
        client_account = db.scalar(
            select(ClientAccount).where(
                ClientAccount.clinic_id == clinic_id,
                ClientAccount.user_id == existing_user.id,
            )
        )
        if client_account is not None:
            raise HTTPException(status_code=409, detail="Este e-mail está vinculado a uma conta individual de cliente.")
        if manager.role == "attendant":
            raise HTTPException(status_code=409, detail="O vínculo com uma conta existente exige um Master.")
        if not existing_user.is_active:
            raise HTTPException(status_code=409, detail="A conta existente está inativa.")
        user = existing_user
        temporary_password = None
    else:
        temporary_password = generate_temporary_password()
        user = User(
            email=payload.email,
            full_name=payload.full_name,
            password_hash=hash_password(temporary_password),
            is_active=True,
            must_change_password=True,
            temporary_password_expires_at=utc_now() + TEMPORARY_PASSWORD_TTL,
        )
        db.add(user)
        db.flush()

    membership = ClinicMembership(
        clinic_id=clinic_id,
        user_id=user.id,
        role=payload.role,
        profile_code=profile,
        is_active=True,
        credential_delivery_status="pending" if temporary_password else None,
    )
    db.add(membership)
    db.flush()
    _audit(db, clinic_id, identity.user.id, "collaborator.created", "membership", membership.id, {"role": payload.role, "profile_code": profile or ROLE_PROFILE[payload.role]})
    db.commit()

    if temporary_password is not None:
        delivered = send_temporary_access_email(
            user.email,
            temporary_password,
            account_type="de colaborador",
        )
        membership.credential_delivery_status = "sent" if delivered else "failed"
        membership.credential_sent_at = utc_now() if delivered else None
        _audit(
            db,
            clinic_id,
            identity.user.id,
            "collaborator.credential_delivery",
            "membership",
            membership.id,
            {"status": membership.credential_delivery_status},
        )
        db.commit()
    db.refresh(membership)
    db.refresh(user)
    return _response(membership, user)


@router.put("/collaborators/{user_id}", response_model=CollaboratorResponse)
def update_collaborator(
    clinic_id: UUID,
    user_id: UUID,
    payload: CollaboratorPayload,
    identity: Identity = Depends(get_identity),
    db: Session = Depends(get_db),
    manager: ClinicMembership = Depends(require_permission("collaborators", "update", lock_clinic=True)),
) -> CollaboratorResponse:
    membership = _membership_for_update(db, clinic_id, user_id)
    user = db.get(User, membership.user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="Colaborador não encontrado.")
    if payload.email != user.email:
        raise HTTPException(
            status_code=409,
            detail="A alteração de e-mail exige confirmação pelo novo endereço.",
        )
    if manager.role != "owner" and (membership.role in MASTER_ROLES or payload.role in MASTER_ROLES):
        raise HTTPException(status_code=403, detail="Somente um Master Owner pode alterar perfil Master.")
    _protect_last_master(db, clinic_id, membership, payload.role)
    profile_code = payload.profile_code
    if "profile_code" not in payload.model_fields_set and ROLE_PROFILE[payload.role] == ROLE_PROFILE[membership.role]:
        profile_code = membership.profile_code
    profile = _assigned_profile(db, clinic_id, payload.role, profile_code, current_code=membership.profile_code)
    _check_operational_scope(db, clinic_id, manager, membership.role, membership.profile_code)
    changed_access = membership.role != payload.role or membership.profile_code != profile
    if changed_access and (manager.role == "attendant" or user.id == identity.user.id):
        raise HTTPException(status_code=403, detail="Esta alteração de perfil não é permitida.")
    if user.full_name != payload.full_name:
        shared = db.scalar(select(ClinicMembership.id).where(
            ClinicMembership.user_id == user.id, ClinicMembership.clinic_id != clinic_id,
        ).limit(1)) or db.scalar(select(ClientAccount.id).where(ClientAccount.user_id == user.id).limit(1))
        if shared:
            raise HTTPException(status_code=409, detail="O nome pertence a uma conta compartilhada entre vínculos.")
        user.full_name = payload.full_name
    membership.role = payload.role
    membership.profile_code = profile
    if changed_access:
        revoke_user_sessions(db, [user.id])
    _audit(
        db,
        clinic_id,
        identity.user.id,
        "collaborator.updated",
        "membership",
        membership.id,
        {"role": payload.role, "profile_code": profile or ROLE_PROFILE[payload.role], "access_changed": changed_access},
    )
    db.commit()
    db.refresh(membership)
    db.refresh(user)
    return _response(membership, user)


def _set_collaborator_active(
    clinic_id: UUID,
    user_id: UUID,
    *,
    active: bool,
    identity: Identity,
    manager: ClinicMembership,
    db: Session,
) -> CollaboratorResponse:
    membership = _membership_for_update(db, clinic_id, user_id)
    user = db.get(User, membership.user_id)
    if user is None:
        raise HTTPException(status_code=404, detail="Colaborador não encontrado.")
    if manager.role != "owner" and membership.role in MASTER_ROLES:
        raise HTTPException(status_code=403, detail="Somente um Master Owner pode alterar conta Master.")
    _check_operational_scope(db, clinic_id, manager, membership.role, membership.profile_code)
    if manager.role == "attendant" and user.id == identity.user.id:
        raise HTTPException(status_code=403, detail="Não é permitido alterar a situação do próprio vínculo.")
    if not active and membership.is_active:
        _protect_last_master(db, clinic_id, membership)
    membership.is_active = active
    revoke_user_sessions(db, [user.id])
    action = "collaborator.reactivated" if active else "collaborator.deactivated"
    _audit(db, clinic_id, identity.user.id, action, "membership", membership.id, {"role": membership.role})
    db.commit()
    db.refresh(membership)
    db.refresh(user)
    return _response(membership, user)


@router.post("/collaborators/{user_id}/deactivate", response_model=CollaboratorResponse)
def deactivate_collaborator(
    clinic_id: UUID,
    user_id: UUID,
    identity: Identity = Depends(get_identity),
    manager: ClinicMembership = Depends(require_permission("collaborators", "deactivate", lock_clinic=True)),
    db: Session = Depends(get_db),
) -> CollaboratorResponse:
    return _set_collaborator_active(
        clinic_id,
        user_id,
        active=False,
        identity=identity,
        manager=manager,
        db=db,
    )


@router.post("/collaborators/{user_id}/reactivate", response_model=CollaboratorResponse)
def reactivate_collaborator(
    clinic_id: UUID,
    user_id: UUID,
    identity: Identity = Depends(get_identity),
    manager: ClinicMembership = Depends(require_permission("collaborators", "administer", lock_clinic=True)),
    db: Session = Depends(get_db),
) -> CollaboratorResponse:
    return _set_collaborator_active(
        clinic_id,
        user_id,
        active=True,
        identity=identity,
        manager=manager,
        db=db,
    )



def _profile_rules(db: Session, clinic_id: UUID, code: str) -> dict[tuple[str, str], bool]:
    rows = db.execute(select(ClinicPermission.resource, ClinicPermission.action, ClinicPermission.allowed).where(
        ClinicPermission.clinic_id == clinic_id, ClinicPermission.profile_code == code,
    ))
    return {(resource, action): allowed for resource, action, allowed in rows}


def _editable_rule(base: str, resource: str, action: str) -> bool:
    if base == "master" or resource == "own_password" or resource not in RESOURCE_ACCESS:
        return False
    return PROFILE_ROLE[base] in RESOURCE_ACCESS[resource][2].get(action, ())


def _profile_response(db: Session, clinic_id: UUID, code: str) -> ClinicProfileResponse:
    profile = db.get(ClinicProfile, (clinic_id, code))
    base = profile.base_code if profile else code
    name, description = (profile.name, profile.description) if profile else PROFILE_DEFAULTS[code]
    defaults = baseline_permissions(PROFILE_ROLE[base])
    rules = _profile_rules(db, clinic_id, code)
    return ClinicProfileResponse(
        code=code,
        base_code=base,
        name=name,
        description=description,
        is_active=profile.is_active if profile else True,
        permissions=[
            ProfilePermissionResponse(
                resource=resource, action=action, label=label, parent=parent,
                allowed=rules.get((resource, action), code == base or resource == "own_password"),
                configurable=_editable_rule(base, resource, action),
            )
            for resource, (label, parent, _) in RESOURCE_ACCESS.items()
            for action in sorted(defaults[resource])
        ],
    )


@router.get("/profiles", response_model=list[ClinicProfileResponse])
def list_profiles(
    clinic_id: UUID,
    db: Session = Depends(get_db),
    _master: ClinicMembership = Depends(require_permission("profiles", "view")),
) -> list[ClinicProfileResponse]:
    custom = db.scalars(select(ClinicProfile.code).where(
        ClinicProfile.clinic_id == clinic_id, ClinicProfile.code.not_in(PROFILE_DEFAULTS),
    ).order_by(ClinicProfile.name))
    return [_profile_response(db, clinic_id, code) for code in (*PROFILE_DEFAULTS, *custom)]


def _save_profile(
    db: Session, clinic_id: UUID, code: str, payload: ClinicProfilePayload, identity: Identity, *, creating: bool,
) -> ClinicProfileResponse:
    profile = db.get(ClinicProfile, (clinic_id, code))
    if creating and (profile is not None or code in PROFILE_DEFAULTS):
        raise HTTPException(status_code=409, detail="Este código de perfil já está em uso.")
    if not creating and profile is None and code not in PROFILE_DEFAULTS:
        raise HTTPException(status_code=404, detail="Perfil não encontrado.")
    if code == "master" and not payload.is_active:
        raise HTTPException(status_code=409, detail="O perfil Master deve permanecer ativo.")
    base = profile.base_code if profile else "attendant" if creating else code
    changes = {}
    for permission in payload.permissions:
        key = (permission.resource, permission.action)
        if key in changes or not _editable_rule(base, *key):
            raise HTTPException(status_code=422, detail="Permissão duplicada ou fora dos limites do perfil.")
        changes[key] = permission.allowed

    old_active = profile.is_active if profile else True
    old_rules = _profile_rules(db, clinic_id, code)
    if profile is None:
        profile = ClinicProfile(clinic_id=clinic_id, code=code, base_code=base)
        db.add(profile)
    profile.name = payload.name
    profile.description = payload.description
    profile.is_active = payload.is_active
    db.flush()

    default = code == base
    for (resource, action), allowed in changes.items():
        override = db.get(ClinicPermission, (clinic_id, code, resource, action))
        if allowed == default and override is not None:
            db.delete(override)
        elif allowed != default and override is None:
            db.add(ClinicPermission(
                clinic_id=clinic_id, profile_code=code, resource=resource, action=action, allowed=allowed,
            ))
    db.flush()
    new_rules = _profile_rules(db, clinic_id, code)
    if not creating and (old_active != profile.is_active or old_rules != new_rules):
        if code == "client":
            users = select(ClientAccount.user_id).where(ClientAccount.clinic_id == clinic_id)
        else:
            users = select(ClinicMembership.user_id).where(ClinicMembership.clinic_id == clinic_id)
            if default:
                roles = [role for role, profile_code in ROLE_PROFILE.items() if profile_code == code]
                users = users.where(ClinicMembership.role.in_(roles))
            else:
                users = users.where(ClinicMembership.profile_code == code)
        revoke_user_sessions(db, list(db.scalars(users)))
    _audit(
        db, clinic_id, identity.user.id, "access.profile_created" if creating else "access.profile_updated", "profile", code,
        {
            "is_active": profile.is_active,
            "changed_permissions": [
                {"resource": resource, "action": action, "allowed": new_rules.get((resource, action), default)}
                for resource, action in sorted(old_rules.keys() ^ new_rules.keys())
            ],
        },
    )
    db.commit()
    return _profile_response(db, clinic_id, code)


@router.post("/profiles", response_model=ClinicProfileResponse, status_code=201)
def create_profile(
    clinic_id: UUID,
    payload: ClinicProfileCreate,
    identity: Identity = Depends(get_identity),
    db: Session = Depends(get_db),
    _master: ClinicMembership = Depends(require_permission("profiles", "administer", lock_clinic=True)),
) -> ClinicProfileResponse:
    return _save_profile(db, clinic_id, payload.code, payload, identity, creating=True)


@router.put("/profiles/{code}", response_model=ClinicProfileResponse)
def update_profile(
    clinic_id: UUID,
    code: str,
    payload: ClinicProfilePayload,
    identity: Identity = Depends(get_identity),
    db: Session = Depends(get_db),
    _master: ClinicMembership = Depends(require_permission("profiles", "administer", lock_clinic=True)),
) -> ClinicProfileResponse:
    return _save_profile(db, clinic_id, code, payload, identity, creating=False)


def _client_account_or_404(
    db: Session, clinic_id: UUID, identity: Identity, resource: str
) -> tuple[ClientAccount, Client]:
    row = db.execute(
        select(ClientAccount, Client)
        .join(Client, (Client.id == ClientAccount.client_id) & (Client.clinic_id == ClientAccount.clinic_id))
        .join(Clinic, Clinic.id == ClientAccount.clinic_id)
        .where(
            ClientAccount.clinic_id == clinic_id,
            ClientAccount.user_id == identity.user.id,
            Client.is_active.is_(True),
            Clinic.is_active.is_(True),
        )
    ).first()
    if row is None or row[0].email_verified_at is None:
        raise HTTPException(status_code=404, detail="Conta de cliente não encontrada.")
    if "view" not in effective_permissions(db, clinic_id, "client").get(resource, ()):
        raise HTTPException(status_code=403, detail="Permissão insuficiente para esta operação.")
    return row


@router.get("/client-portal/profile", response_model=ClientPortalProfile)
def client_profile(
    clinic_id: UUID,
    identity: Identity = Depends(get_identity),
    db: Session = Depends(get_db),
) -> ClientPortalProfile:
    account, client = _client_account_or_404(db, clinic_id, identity, "own_profile")
    _audit(db, clinic_id, identity.user.id, "client.portal_profile_read", "client", client.id)
    db.commit()
    return ClientPortalProfile(
        id=client.id,
        full_name=client.full_name,
        phone=client.phone,
        email=client.email,
        address=client.address,
        postal_code=client.postal_code,
        city=client.city,
        cpf=client.cpf,
        birth_date=client.birth_date,
        gender=client.gender,
    )


@router.get("/client-portal/appointments", response_model=list[ClientPortalAppointment])
def client_appointments(
    clinic_id: UUID,
    identity: Identity = Depends(get_identity),
    db: Session = Depends(get_db),
) -> list[ClientPortalAppointment]:
    _account, client = _client_account_or_404(db, clinic_id, identity, "own_appointments")
    rows = db.execute(
        select(Appointment, Professional.full_name)
        .join(Professional, (Professional.id == Appointment.professional_id) & (Professional.clinic_id == Appointment.clinic_id))
        .where(Appointment.clinic_id == clinic_id, Appointment.client_id == client.id)
        .order_by(Appointment.starts_at.desc())
        .limit(500)
    ).all()
    _audit(db, clinic_id, identity.user.id, "client.portal_appointments_read", "client", client.id, {"count": len(rows)})
    db.commit()
    return [
        ClientPortalAppointment(
            id=item.id,
            appointment_type=item.appointment_type,
            starts_at=item.starts_at,
            ends_at=item.ends_at,
            status=item.status,
            professional_name=professional_name,
        )
        for item, professional_name in rows
    ]


@router.get("/client-portal/anamneses", response_model=list[ClientPortalAnamnesisSummary])
def client_anamneses(
    clinic_id: UUID,
    identity: Identity = Depends(get_identity),
    db: Session = Depends(get_db),
) -> list[ClientPortalAnamnesisSummary]:
    _account, client = _client_account_or_404(db, clinic_id, identity, "own_anamneses")
    rows = db.execute(
        select(Anamnesis, QuestionnaireVersion.version)
        .join(QuestionnaireVersion, (QuestionnaireVersion.id == Anamnesis.questionnaire_version_id) & (QuestionnaireVersion.clinic_id == Anamnesis.clinic_id))
        .where(
            Anamnesis.clinic_id == clinic_id,
            Anamnesis.client_id == client.id,
            Anamnesis.status == "confirmed",
        )
        .order_by(Anamnesis.created_at.desc())
        .limit(500)
    ).all()
    _audit(db, clinic_id, identity.user.id, "client.portal_anamneses_read", "client", client.id, {"count": len(rows)})
    db.commit()
    return [
        ClientPortalAnamnesisSummary(
            id=item.id,
            status=item.status,
            questionnaire_version=version,
            created_at=item.created_at,
            confirmed_at=item.confirmed_at,
        )
        for item, version in rows
    ]


@router.get(
    "/client-portal/anamneses/{anamnesis_id}",
    response_model=ClientPortalAnamnesisDetail,
)
def client_anamnesis_detail(
    clinic_id: UUID,
    anamnesis_id: UUID,
    identity: Identity = Depends(get_identity),
    db: Session = Depends(get_db),
) -> ClientPortalAnamnesisDetail:
    _account, client = _client_account_or_404(db, clinic_id, identity, "own_anamneses")
    row = db.execute(
        select(Anamnesis, QuestionnaireVersion)
        .join(QuestionnaireVersion, (QuestionnaireVersion.id == Anamnesis.questionnaire_version_id) & (QuestionnaireVersion.clinic_id == Anamnesis.clinic_id))
        .where(
            Anamnesis.id == anamnesis_id,
            Anamnesis.clinic_id == clinic_id,
            Anamnesis.client_id == client.id,
            Anamnesis.status == "confirmed",
        )
    ).first()
    if row is None:
        raise HTTPException(status_code=404, detail="Ficha não encontrada.")
    item, questionnaire = row
    _audit(db, clinic_id, identity.user.id, "client.portal_anamnesis_read", "anamnesis", item.id)
    db.commit()
    return ClientPortalAnamnesisDetail(
        id=item.id,
        status=item.status,
        questionnaire_version=questionnaire.version,
        created_at=item.created_at,
        confirmed_at=item.confirmed_at,
        title=questionnaire.title,
        questionnaire_schema=questionnaire.schema_json,
        answers=item.answers_json,
    )

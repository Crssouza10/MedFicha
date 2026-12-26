from uuid import UUID

from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.models import AuthSession, ClinicPermission, ClinicProfile, User, utc_now

PROFILE_DEFAULTS = {
    "master": ("Master", "Acesso completo aos módulos autorizados da própria clínica."),
    "attendant": ("Atendente", "Operação e cadastros da clínica, conforme permissões."),
    "client": ("Usuário/Cliente", "Consulta e gerenciamento da própria conta."),
}
ROLE_PROFILE = {
    "owner": "master", "admin": "master", "attendant": "attendant",
    "professional": "attendant", "client": "client",
}

# Each resource and operation explicitly declares the roles that may ever use it.
MASTER = ("owner", "admin")
OPERATIONAL = (*MASTER, "attendant")
PROFESSIONAL = (*OPERATIONAL, "professional")
RESOURCE_ACCESS = {
    "clients": ("Cadastro do Cliente", None, {action: OPERATIONAL for action in ("view", "create", "update", "deactivate")}),
    "intake": ("Envio de Ficha", "clients", {"create": OPERATIONAL, "deactivate": OPERATIONAL}),
    "anamneses": ("Fichas de Anamnese", "clients", {"view": OPERATIONAL}),
    "professionals": ("Cadastro de Profissionais", None, {
        "view": PROFESSIONAL, "create": OPERATIONAL, "update": OPERATIONAL, "deactivate": OPERATIONAL,
    }),
    "work_days": ("Horários de Atendimento", "professionals", {"view": PROFESSIONAL, "update": OPERATIONAL}),
    "appointments": ("Agendamentos da Clínica", None, {
        "view": PROFESSIONAL, "create": PROFESSIONAL, "deactivate": PROFESSIONAL,
    }),
    "collaborators": ("Cadastro dos Colaboradores", None, {
        action: OPERATIONAL for action in ("view", "create", "update", "deactivate", "administer")
    }),
    "profiles": ("Cadastro de Perfil", None, {"view": MASTER, "administer": MASTER}),
    "own_profile": ("Dados Cadastrais Próprios", None, {"view": ("client",)}),
    "own_anamneses": ("Fichas e Histórico Próprios", "own_profile", {"view": ("client",)}),
    "own_appointments": ("Agendamentos Próprios", "own_profile", {"view": ("client",)}),
    "own_password": ("Minha Senha", None, {"update": (*PROFESSIONAL, "client")}),
}
PROFILE_ROLE = {"master": "owner", "attendant": "attendant", "client": "client"}


def baseline_permissions(role: str) -> dict[str, set[str]]:
    return {
        resource: {action for action, roles in actions.items() if role in roles}
        for resource, (_, _, actions) in RESOURCE_ACCESS.items()
    }


def effective_permissions(
    db: Session, clinic_id: UUID, role: str, assigned_profile: str | None = None,
) -> dict[str, list[str]]:
    code = ROLE_PROFILE.get(role)
    if code is None:
        return {}
    permissions = baseline_permissions(role)
    if code != "master":
        profile = db.get(ClinicProfile, (clinic_id, code))
        if profile is not None and not profile.is_active:
            return {"own_password": ["update"]}
        denied = db.execute(select(ClinicPermission.resource, ClinicPermission.action).where(
            ClinicPermission.clinic_id == clinic_id, ClinicPermission.profile_code == code,
            ClinicPermission.allowed.is_(False),
        ))
        for resource, action in denied:
            if resource in permissions and resource != "own_password":
                permissions[resource].discard(action)
    if assigned_profile is not None:
        profile = db.get(ClinicProfile, (clinic_id, assigned_profile))
        if code != "attendant" or profile is None or profile.base_code != code or not profile.is_active:
            return {"own_password": ["update"]}
        granted = set(db.execute(select(ClinicPermission.resource, ClinicPermission.action).where(
            ClinicPermission.clinic_id == clinic_id, ClinicPermission.profile_code == assigned_profile,
            ClinicPermission.allowed.is_(True),
        )).all())
        permissions = {
            resource: {action for action in actions if resource == "own_password" or (resource, action) in granted}
            for resource, actions in permissions.items()
        }
    return {resource: sorted(actions) for resource, actions in permissions.items() if actions}


def revoke_user_sessions(db: Session, user_ids: list[UUID]) -> None:
    if not user_ids:
        return
    # This lock shares the ordering used by login before it creates a session.
    db.scalars(select(User.id).where(User.id.in_(user_ids)).order_by(User.id).with_for_update()).all()
    db.execute(update(AuthSession).where(
        AuthSession.user_id.in_(user_ids), AuthSession.revoked_at.is_(None),
    ).values(revoked_at=utc_now()))

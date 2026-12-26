from dataclasses import dataclass
from datetime import datetime, timezone
from uuid import UUID

from fastapi import Depends, HTTPException, status
from fastapi.security import HTTPAuthorizationCredentials, HTTPBearer
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.database import get_db
from app.models import AuthSession, Clinic, ClinicMembership, User
from app.permissions import effective_permissions
from app.security import hash_token

bearer_scheme = HTTPBearer(auto_error=False)


@dataclass(frozen=True)
class Identity:
    user: User
    session: AuthSession


def _get_identity(
    credentials: HTTPAuthorizationCredentials | None,
    db: Session,
    *,
    allow_password_change: bool,
) -> Identity:
    if credentials is None or credentials.scheme.lower() != "bearer":
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated.")
    session_record = db.scalar(
        select(AuthSession).where(AuthSession.token_hash == hash_token(credentials.credentials))
    )
    now = datetime.now(timezone.utc)
    expires_at = session_record.expires_at if session_record is not None else None
    if expires_at is not None and expires_at.tzinfo is None:
        expires_at = expires_at.replace(tzinfo=timezone.utc)
    if (
        session_record is None
        or session_record.revoked_at is not None
        or expires_at <= now
    ):
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated.")
    user = db.get(User, session_record.user_id)
    if user is None or not user.is_active:
        raise HTTPException(status_code=status.HTTP_401_UNAUTHORIZED, detail="Not authenticated.")
    temporary_expiry = user.temporary_password_expires_at
    if temporary_expiry is not None and temporary_expiry.tzinfo is None:
        temporary_expiry = temporary_expiry.replace(tzinfo=timezone.utc)
    if user.must_change_password and temporary_expiry is not None and temporary_expiry <= now:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Senha provisória expirada. Solicite a recuperação de senha.",
        )
    if user.must_change_password and not allow_password_change:
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Atualize a senha provisória antes de acessar os dados.",
        )
    return Identity(user=user, session=session_record)


def get_identity(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> Identity:
    return _get_identity(credentials, db, allow_password_change=False)


def get_identity_allow_password_change(
    credentials: HTTPAuthorizationCredentials | None = Depends(bearer_scheme),
    db: Session = Depends(get_db),
) -> Identity:
    return _get_identity(credentials, db, allow_password_change=True)


def require_permission(resource: str, action: str, *, lock_clinic: bool = False):
    def dependency(
        clinic_id: UUID,
        identity: Identity = Depends(get_identity),
        db: Session = Depends(get_db),
    ) -> ClinicMembership:
        if lock_clinic and db.scalar(
            select(Clinic.id).where(Clinic.id == clinic_id, Clinic.is_active.is_(True)).with_for_update()
        ) is None:
            raise HTTPException(status_code=404, detail="Clinic not found.")
        if lock_clinic and db.scalar(select(AuthSession.id).where(
            AuthSession.id == identity.session.id, AuthSession.revoked_at.is_(None),
        )) is None:
            raise HTTPException(status_code=401, detail="Not authenticated.")
        membership = db.scalar(
            select(ClinicMembership).join(Clinic, Clinic.id == ClinicMembership.clinic_id).where(
                ClinicMembership.clinic_id == clinic_id,
                ClinicMembership.user_id == identity.user.id,
                ClinicMembership.is_active.is_(True),
                Clinic.is_active.is_(True),
            )
        )
        if membership is None:
            raise HTTPException(status_code=404, detail="Clinic not found.")
        permissions = effective_permissions(db, clinic_id, membership.role, membership.profile_code)
        if action not in permissions.get(resource, ()):
            raise HTTPException(status_code=403, detail="Permissão insuficiente para esta operação.")
        return membership

    return dependency

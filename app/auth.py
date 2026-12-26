from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select, update
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.dependencies import Identity, get_identity, get_identity_allow_password_change
from app.models import (
    AuditEvent,
    AuthSession,
    Client,
    ClientAccount,
    Clinic,
    ClinicMembership,
    User,
    utc_now,
)
from app.permissions import ROLE_PROFILE, effective_permissions
from app.schemas import (
    ClinicMembershipResponse,
    LoginRequest,
    LoginResponse,
    PasswordChangeRequest,
    PasswordResetResponse,
    UserResponse,
)
from app.security import generate_session_token, hash_password, hash_token, verify_password

router = APIRouter(prefix="/api/v1/auth", tags=["authentication"])
INVALID_CREDENTIALS = "E-mail ou senha inválidos."


@router.post("/login", response_model=LoginResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> LoginResponse:
    user = db.scalar(select(User).where(User.email == payload.email).with_for_update())
    if user is None or not user.is_active or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=INVALID_CREDENTIALS,
        )

    now = utc_now()
    temporary_expiry = user.temporary_password_expires_at
    if temporary_expiry is not None and temporary_expiry.tzinfo is None:
        temporary_expiry = temporary_expiry.replace(tzinfo=timezone.utc)
    if user.must_change_password and temporary_expiry is not None and temporary_expiry <= now:
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail=INVALID_CREDENTIALS,
        )

    if user.must_change_password:
        for account in db.scalars(
            select(ClientAccount).where(ClientAccount.user_id == user.id)
        ):
            account.email_verified_at = now
        for membership in db.scalars(
            select(ClinicMembership).where(
                ClinicMembership.user_id == user.id,
                ClinicMembership.is_active.is_(True),
            )
        ):
            membership.email_verified_at = now

    raw_token = generate_session_token()
    expires_at = now + timedelta(minutes=get_settings().session_ttl_minutes)
    session = AuthSession(
        user_id=user.id,
        token_hash=hash_token(raw_token),
        expires_at=expires_at,
    )
    db.add(session)
    db.add(
        AuditEvent(
            actor_user_id=user.id,
            action="auth.login",
            object_type="user",
            object_id=str(user.id),
            details={},
        )
    )
    db.commit()
    return LoginResponse(
        access_token=raw_token,
        expires_at=expires_at,
        user=UserResponse.model_validate(user),
        must_change_password=user.must_change_password,
    )


@router.get("/memberships", response_model=list[ClinicMembershipResponse])
def memberships(
    identity: Identity = Depends(get_identity_allow_password_change),
    db: Session = Depends(get_db),
) -> list[ClinicMembershipResponse]:
    rows = db.execute(
        select(ClinicMembership, Clinic)
        .join(Clinic, Clinic.id == ClinicMembership.clinic_id)
        .where(
            ClinicMembership.user_id == identity.user.id,
            ClinicMembership.is_active.is_(True),
            Clinic.is_active.is_(True),
        )
        .order_by(Clinic.name)
    ).all()
    result = {
        str(membership.clinic_id): ClinicMembershipResponse(
            clinic_id=membership.clinic_id,
            clinic_name=clinic.name,
            timezone_name=clinic.timezone_name,
            role=membership.role,
            profile_code=membership.profile_code or ROLE_PROFILE[membership.role],
            permissions=effective_permissions(db, clinic.id, membership.role, membership.profile_code),
        )
        for membership, clinic in rows
    }
    client_rows = db.execute(
        select(ClientAccount, Client, Clinic)
        .join(Client, (Client.id == ClientAccount.client_id) & (Client.clinic_id == ClientAccount.clinic_id))
        .join(Clinic, Clinic.id == ClientAccount.clinic_id)
        .where(
            ClientAccount.user_id == identity.user.id,
            Client.is_active.is_(True),
            Clinic.is_active.is_(True),
        )
        .order_by(Clinic.name)
    ).all()
    for _account, _client, clinic in client_rows:
        result.setdefault(
            str(clinic.id),
            ClinicMembershipResponse(
                clinic_id=clinic.id,
                clinic_name=clinic.name,
                timezone_name=clinic.timezone_name,
                role="client",
                profile_code="client",
                permissions=effective_permissions(db, clinic.id, "client"),
            ),
        )
    return sorted(result.values(), key=lambda item: item.clinic_name.lower())


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(
    identity: Identity = Depends(get_identity_allow_password_change),
    db: Session = Depends(get_db),
) -> None:
    identity.session.revoked_at = datetime.now(timezone.utc)
    db.add(
        AuditEvent(
            actor_user_id=identity.user.id,
            action="auth.logout",
            object_type="session",
            object_id=str(identity.session.id),
            details={},
        )
    )
    db.commit()


@router.get("/me", response_model=UserResponse)
def me(identity: Identity = Depends(get_identity)) -> UserResponse:
    return UserResponse.model_validate(identity.user)


@router.post("/password/change", response_model=PasswordResetResponse)
def change_password(
    payload: PasswordChangeRequest,
    identity: Identity = Depends(get_identity_allow_password_change),
    db: Session = Depends(get_db),
) -> PasswordResetResponse:
    if not verify_password(payload.current_password, identity.user.password_hash):
        raise HTTPException(status_code=400, detail="A senha atual está incorreta.")
    if verify_password(payload.new_password, identity.user.password_hash):
        raise HTTPException(status_code=422, detail="Escolha uma senha diferente da atual.")

    now = utc_now()
    identity.user.password_hash = hash_password(payload.new_password)
    identity.user.must_change_password = False
    identity.user.temporary_password_expires_at = None
    db.execute(
        update(AuthSession)
        .where(AuthSession.user_id == identity.user.id, AuthSession.revoked_at.is_(None))
        .values(revoked_at=now)
    )
    db.add(
        AuditEvent(
            actor_user_id=identity.user.id,
            action="auth.password_changed",
            object_type="user",
            object_id=str(identity.user.id),
            details={},
        )
    )
    db.commit()
    return PasswordResetResponse(message="Senha atualizada. Entre novamente no sistema.")


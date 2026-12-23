from datetime import datetime, timedelta, timezone

from fastapi import APIRouter, Depends, HTTPException, status
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.config import get_settings
from app.database import get_db
from app.dependencies import Identity, get_identity
from app.models import AuditEvent, AuthSession, Clinic, ClinicMembership, User
from app.schemas import ClinicMembershipResponse, LoginRequest, LoginResponse, UserResponse
from app.security import generate_session_token, hash_token, verify_password

router = APIRouter(prefix="/api/v1/auth", tags=["authentication"])


@router.post("/login", response_model=LoginResponse)
def login(payload: LoginRequest, db: Session = Depends(get_db)) -> LoginResponse:
    user = db.scalar(select(User).where(User.email == payload.email))
    if user is None or not user.is_active or not verify_password(payload.password, user.password_hash):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid email or password.",
        )

    raw_token = generate_session_token()
    expires_at = datetime.now(timezone.utc) + timedelta(
        minutes=get_settings().session_ttl_minutes
    )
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
    )


@router.get("/memberships", response_model=list[ClinicMembershipResponse])
def memberships(
    identity: Identity = Depends(get_identity),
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
    return [
        ClinicMembershipResponse(
            clinic_id=membership.clinic_id,
            clinic_name=clinic.name,
            timezone_name=clinic.timezone_name,
            role=membership.role,
        )
        for membership, clinic in rows
    ]


@router.post("/logout", status_code=status.HTTP_204_NO_CONTENT)
def logout(identity: Identity = Depends(get_identity), db: Session = Depends(get_db)) -> None:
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

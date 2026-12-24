from fastapi import Depends, FastAPI, HTTPException, status
from sqlalchemy import text
from sqlalchemy.orm import Session
from starlette.middleware.cors import CORSMiddleware

from app.access_api import router as access_router
from app.api import public_router, router
from app.auth import router as auth_router
from app.config import get_settings
from app.database import get_db
from app.functional_api import router as functional_router
from app.public_booking import router as public_booking_router

settings = get_settings()
app = FastAPI(
    title="MEDFICHA API",
    version="0.1.0",
    description="Development foundation. Do not submit real patient data.",
)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.allowed_origins,
    allow_credentials=False,
    allow_methods=["GET", "POST", "PUT", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type"],
)
app.include_router(auth_router)
app.include_router(access_router)
app.include_router(router)
app.include_router(functional_router)
app.include_router(public_router)
app.include_router(public_booking_router)


@app.get("/health", tags=["operations"])
def health() -> dict[str, str]:
    return {"status": "ok"}


@app.get("/ready", tags=["operations"])
def readiness(db: Session = Depends(get_db)) -> dict[str, str]:
    try:
        db.execute(text("SELECT 1"))
    except Exception as exc:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Database readiness check failed.",
        ) from exc
    return {"status": "ready"}


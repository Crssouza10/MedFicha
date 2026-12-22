import re
import uuid
from datetime import datetime
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=1024)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        normalized = value.strip().lower()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", normalized):
            raise ValueError("Enter a valid email address.")
        return normalized


class UserResponse(BaseModel):
    id: uuid.UUID
    email: str
    full_name: str

    model_config = ConfigDict(from_attributes=True)


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_at: datetime
    user: UserResponse


class ClientSummary(BaseModel):
    id: uuid.UUID
    full_name: str

    model_config = ConfigDict(from_attributes=True)


class IntakeLinkRequest(BaseModel):
    client_id: uuid.UUID
    expires_in_hours: int = Field(default=24, ge=1, le=72)


class IntakeLinkResponse(BaseModel):
    id: uuid.UUID
    token: str
    expires_at: datetime


class IntakeLinkRevoked(BaseModel):
    id: uuid.UUID
    revoked: bool


class IntakeView(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    questionnaire_version: int
    title: str
    questionnaire_schema: dict[str, Any] = Field(alias="schema")
    status: str


class AnswersRequest(BaseModel):
    answers: dict[str, Any] = Field(min_length=1, max_length=100)


class IntakeConfirmation(BaseModel):
    id: uuid.UUID
    status: str
    confirmed_at: datetime

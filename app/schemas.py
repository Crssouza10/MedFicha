import re
import uuid
from datetime import date, datetime, time
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, field_validator, model_validator

from app.normalization import normalize_cpf, normalize_email, normalize_phone_br, normalize_postal_code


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


class PasswordResetRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)

    @field_validator("email")
    @classmethod
    def normalize_email_value(cls, value: str) -> str:
        normalized = normalize_email(value)
        if normalized is None:
            raise ValueError("Informe um e-mail válido.")
        return normalized


class PasswordResetConfirmRequest(BaseModel):
    token: str = Field(min_length=32, max_length=256)
    new_password: str = Field(min_length=12, max_length=1024)


class PasswordResetResponse(BaseModel):
    message: str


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
    clinic_date: date
    status: str
    answers: dict[str, Any] = Field(default_factory=dict)

class AnswersRequest(BaseModel):
    answers: dict[str, Any] = Field(min_length=1, max_length=100)


class IntakeConfirmation(BaseModel):
    id: uuid.UUID
    status: str
    confirmed_at: datetime


class ClinicMembershipResponse(BaseModel):
    clinic_id: uuid.UUID
    clinic_name: str
    timezone_name: str
    role: str


class ClientPayload(BaseModel):
    full_name: str = Field(min_length=1, max_length=160)
    phone: str | None = Field(default=None, max_length=32)
    email: str | None = Field(default=None, max_length=320)
    address: str | None = Field(default=None, max_length=240)
    postal_code: str | None = Field(default=None, max_length=16)
    city: str | None = Field(default=None, max_length=120)
    cpf: str | None = Field(default=None, max_length=14)
    birth_date: date | None = None
    gender: str | None = Field(default=None, max_length=40)
    is_active: bool = True

    @field_validator("full_name")
    @classmethod
    def normalize_full_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Nome completo é obrigatório.")
        return value

    @field_validator("phone", "email", "address", "postal_code", "city", "cpf", "gender")
    @classmethod
    def normalize_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None

    @field_validator("email")
    @classmethod
    def validate_client_email(cls, value: str | None) -> str | None:
        return normalize_email(value)

    @field_validator("phone")
    @classmethod
    def validate_client_phone(cls, value: str | None) -> str | None:
        return normalize_phone_br(value)

    @field_validator("cpf")
    @classmethod
    def validate_client_cpf(cls, value: str | None) -> str | None:
        return normalize_cpf(value)

    @field_validator("postal_code")
    @classmethod
    def validate_client_postal_code(cls, value: str | None) -> str | None:
        return normalize_postal_code(value)


class ClientResponse(BaseModel):
    id: uuid.UUID
    full_name: str
    phone: str | None
    email: str | None
    address: str | None
    postal_code: str | None
    city: str | None
    cpf: str | None
    birth_date: date | None
    gender: str | None
    is_active: bool

    model_config = ConfigDict(from_attributes=True)


class WorkDayPayload(BaseModel):
    weekday: int = Field(ge=0, le=6)
    work_start: time
    work_end: time
    break_start: time | None = None
    break_end: time | None = None

    @model_validator(mode="after")
    def validate_work_window(self):
        if self.work_start >= self.work_end:
            raise ValueError("Fim do expediente deve ser posterior ao início.")
        if (self.break_start is None) != (self.break_end is None):
            raise ValueError("Informe o início e o fim do intervalo.")
        if self.break_start is not None:
            if self.break_start >= self.break_end:
                raise ValueError("Fim do intervalo deve ser posterior ao início.")
            if self.break_start < self.work_start or self.break_end > self.work_end:
                raise ValueError("O intervalo deve estar dentro do expediente.")
        return self


class ProfessionalPayload(BaseModel):
    full_name: str = Field(min_length=1, max_length=160)
    phone: str | None = Field(default=None, max_length=32)
    specialty: str | None = Field(default=None, max_length=120)
    registration: str | None = Field(default=None, max_length=64)
    is_active: bool = True
    work_days: list[WorkDayPayload] = Field(default_factory=list, max_length=7)

    @field_validator("full_name")
    @classmethod
    def normalize_professional_name(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Nome completo é obrigatório.")
        return value

    @model_validator(mode="after")
    def unique_weekdays(self):
        weekdays = [day.weekday for day in self.work_days]
        if len(weekdays) != len(set(weekdays)):
            raise ValueError("Há mais de um expediente para o mesmo dia.")
        return self


class WorkDayResponse(BaseModel):
    id: uuid.UUID
    weekday: int
    work_start: time
    work_end: time
    break_start: time | None
    break_end: time | None

    model_config = ConfigDict(from_attributes=True)


class ProfessionalResponse(BaseModel):
    id: uuid.UUID
    full_name: str
    phone: str | None
    specialty: str | None
    registration: str | None
    is_active: bool
    work_days: list[WorkDayResponse]


class PublicClinicSummary(BaseModel):
    id: uuid.UUID
    name: str
    timezone_name: str

    model_config = ConfigDict(from_attributes=True)


class PublicProfessionalSummary(BaseModel):
    id: uuid.UUID
    full_name: str
    work_days: list[WorkDayResponse] = Field(default_factory=list)


class PublicClientRegistrationPayload(BaseModel):
    answers: dict[str, Any] = Field(min_length=1, max_length=100)
    website: str = Field(default="", max_length=200)


class PublicBookingFlowResponse(BaseModel):
    token: str
    expires_at: datetime


class PublicQuestionnaireResponse(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    questionnaire_version: int
    title: str
    questionnaire_schema: dict[str, Any] = Field(alias="schema")
    clinic_date: date


class PublicAvailabilityResponse(BaseModel):
    clinic_id: uuid.UUID
    professional_id: uuid.UUID
    appointment_date: date
    timezone_name: str
    duration_minutes: int
    slots: list[time]


class PublicAppointmentPayload(BaseModel):
    professional_id: uuid.UUID
    appointment_date: date
    start_time: time
    duration_minutes: int = Field(default=60, ge=60, le=60)
    website: str = Field(default="", max_length=200)


class AppointmentPayload(BaseModel):
    client_id: uuid.UUID
    professional_id: uuid.UUID
    appointment_type: str = Field(min_length=1, max_length=40)
    appointment_date: date
    start_time: time
    duration_minutes: int = Field(default=60, ge=15, le=240)

    @field_validator("appointment_type")
    @classmethod
    def normalize_appointment_type(cls, value: str) -> str:
        value = value.strip()
        if not value:
            raise ValueError("Tipo de consulta é obrigatório.")
        return value


class AppointmentResponse(BaseModel):
    id: uuid.UUID
    client_id: uuid.UUID
    client_name: str
    client_phone: str | None
    professional_id: uuid.UUID
    professional_name: str
    appointment_type: str
    starts_at: datetime
    ends_at: datetime
    status: str


class AnamnesisSummary(BaseModel):
    id: uuid.UUID
    client_id: uuid.UUID
    client_name: str
    status: str
    questionnaire_version: int
    created_at: datetime
    confirmed_at: datetime | None


class AnamnesisDetail(AnamnesisSummary):
    questionnaire_schema: dict[str, Any]
    answers: dict[str, Any]

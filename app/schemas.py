import re
import uuid
from datetime import date, datetime, time
from typing import Any

from pydantic import BaseModel, ConfigDict, Field, computed_field, field_validator, model_validator

from app.normalization import (
    CLIENT_PROFILE_ANSWER_TO_FIELD,
    CLIENT_PROFILE_REQUIRED_FIELDS,
    normalize_cpf,
    normalize_email,
    normalize_phone_br,
    normalize_postal_code,
)


class LoginRequest(BaseModel):
    email: str = Field(min_length=3, max_length=320)
    password: str = Field(min_length=1, max_length=1024)

    @field_validator("email")
    @classmethod
    def normalize_email(cls, value: str) -> str:
        normalized = value.strip().lower()
        if not re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", normalized):
            raise ValueError("Informe um e-mail válido.")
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


class PasswordResetConfirmRequest(PasswordResetRequest):
    token: str = Field(min_length=32, max_length=256)
    new_password: str = Field(min_length=12, max_length=1024)


class PasswordChangeRequest(BaseModel):
    current_password: str = Field(min_length=1, max_length=1024)
    new_password: str = Field(min_length=12, max_length=1024)


class PasswordResetResponse(BaseModel):
    message: str


class PasswordResetConfirmResponse(PasswordResetResponse):
    email: str


class UserResponse(BaseModel):
    id: uuid.UUID
    email: str
    full_name: str
    must_change_password: bool = False

    model_config = ConfigDict(from_attributes=True)


class LoginResponse(BaseModel):
    access_token: str
    token_type: str = "bearer"
    expires_at: datetime
    user: UserResponse
    must_change_password: bool = False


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
    url: str
    recipient_phone: str | None


class IntakeWhatsAppRequest(BaseModel):
    client_id: uuid.UUID
    request_id: uuid.UUID


class IntakeWhatsAppResponse(BaseModel):
    message: str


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
    profile_code: str
    permissions: dict[str, list[str]]


class ProfilePermissionInput(BaseModel):
    model_config = ConfigDict(extra="forbid")
    resource: str = Field(min_length=1, max_length=40)
    action: str = Field(min_length=1, max_length=20)
    allowed: bool


class ClinicProfilePayload(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: str = Field(min_length=1, max_length=100)
    description: str = Field(min_length=1, max_length=300)
    is_active: bool
    permissions: list[ProfilePermissionInput] = Field(default_factory=list, max_length=100)


class ProfilePermissionResponse(ProfilePermissionInput):
    label: str
    parent: str | None
    configurable: bool


class ClinicProfileCreate(ClinicProfilePayload):
    code: str = Field(pattern=r"^[a-z][a-z0-9_-]{2,23}$")


class ClinicProfileResponse(BaseModel):
    code: str
    base_code: str
    name: str
    description: str
    is_active: bool
    permissions: list[ProfilePermissionResponse]


class CollaboratorPayload(BaseModel):
    model_config = ConfigDict(extra="forbid")

    full_name: str = Field(min_length=1, max_length=160)
    email: str = Field(min_length=3, max_length=320)
    role: str
    profile_code: str | None = Field(default=None, pattern=r"^[a-z][a-z0-9_-]{2,23}$")

    @field_validator("full_name")
    @classmethod
    def normalize_full_name(cls, value: str) -> str:
        normalized = value.strip()
        if not normalized:
            raise ValueError("Nome completo é obrigatório.")
        return normalized

    @field_validator("email")
    @classmethod
    def normalize_collaborator_email(cls, value: str) -> str:
        normalized = normalize_email(value)
        if normalized is None:
            raise ValueError("Informe um e-mail válido.")
        return normalized

    @field_validator("role")
    @classmethod
    def validate_role(cls, value: str) -> str:
        normalized = value.strip().lower()
        if normalized not in {"owner", "admin", "attendant", "professional"}:
            raise ValueError("Perfil de acesso inválido.")
        return normalized


class CollaboratorResponse(BaseModel):
    user_id: uuid.UUID
    full_name: str
    email: str
    role: str
    profile_code: str
    is_active: bool
    credential_delivery_status: str | None = None
    created_at: datetime


class ClientPortalProfile(BaseModel):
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


class ClientPortalAppointment(BaseModel):
    id: uuid.UUID
    appointment_type: str
    starts_at: datetime
    ends_at: datetime
    status: str
    professional_name: str


class ClientPortalAnamnesisSummary(BaseModel):
    id: uuid.UUID
    status: str
    questionnaire_version: int
    created_at: datetime
    confirmed_at: datetime | None


class ClientPortalAnamnesisDetail(ClientPortalAnamnesisSummary):
    title: str
    questionnaire_schema: dict[str, Any]
    answers: dict[str, Any]


class ClientPayload(BaseModel):
    full_name: str = Field(min_length=1, max_length=160)
    phone: str = Field(min_length=1, max_length=32)
    email: str = Field(min_length=1, max_length=320)
    address: str = Field(min_length=1, max_length=240)
    postal_code: str = Field(min_length=1, max_length=16)
    city: str = Field(min_length=1, max_length=120)
    cpf: str = Field(min_length=1, max_length=14)
    birth_date: date
    gender: str | None = Field(default=None, max_length=40)
    is_active: bool = True

    @field_validator("full_name", "address", "city")
    @classmethod
    def normalize_required_text(cls, value: str, info) -> str:
        value = value.strip()
        if not value:
            labels = {"full_name": "Nome completo", "address": "Endereço", "city": "Cidade"}
            raise ValueError(f"{labels[info.field_name]} é obrigatório.")
        return value

    @field_validator("gender")
    @classmethod
    def normalize_optional_text(cls, value: str | None) -> str | None:
        if value is None:
            return None
        value = value.strip()
        return value or None

    @field_validator("email")
    @classmethod
    def validate_client_email(cls, value: str) -> str:
        normalized = normalize_email(value)
        if normalized is None:
            raise ValueError("E-mail é obrigatório.")
        return normalized

    @field_validator("phone")
    @classmethod
    def validate_client_phone(cls, value: str) -> str:
        normalized = normalize_phone_br(value)
        if normalized is None:
            raise ValueError("Telefone é obrigatório.")
        return normalized

    @field_validator("cpf")
    @classmethod
    def validate_client_cpf(cls, value: str) -> str:
        normalized = normalize_cpf(value)
        if normalized is None:
            raise ValueError("CPF é obrigatório.")
        return normalized

    @field_validator("postal_code")
    @classmethod
    def validate_client_postal_code(cls, value: str) -> str:
        normalized = normalize_postal_code(value)
        if normalized is None:
            raise ValueError("CEP é obrigatório.")
        return normalized

    @field_validator("birth_date")
    @classmethod
    def validate_birth_date(cls, value: date) -> date:
        if value > date.today():
            raise ValueError("Data de nascimento não pode ser futura.")
        return value

    @model_validator(mode="after")
    def validate_required_profile(self):
        missing = [field for field in CLIENT_PROFILE_REQUIRED_FIELDS if not getattr(self, field, None)]
        if missing:
            labels = {field: answer for answer, field in CLIENT_PROFILE_ANSWER_TO_FIELD.items()}
            raise ValueError("Dados obrigatórios ausentes: " + ", ".join(labels[field] for field in missing))
        return self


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
    account_delivery_status: str | None = None
    account_link_status: str | None = None

    model_config = ConfigDict(from_attributes=True)

    @computed_field
    @property
    def missing_required_fields(self) -> list[str]:
        required = {
            "full_name": self.full_name,
            "phone": self.phone,
            "email": self.email,
            "address": self.address,
            "postal_code": self.postal_code,
            "city": self.city,
            "cpf": self.cpf,
            "birth_date": self.birth_date,
        }
        return [field for field, value in required.items() if value is None or isinstance(value, str) and not value.strip()]

    @computed_field
    @property
    def profile_complete(self) -> bool:
        return not self.missing_required_fields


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



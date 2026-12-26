from functools import lru_cache

from pydantic import Field, field_validator
from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    app_env: str = Field(default="development", alias="APP_ENV")
    whatsapp_enabled: bool = Field(default=False, alias="WHATSAPP_ENABLED")
    database_url: str | None = Field(default=None, alias="DATABASE_URL")
    cors_origins: str = Field(
        default="http://localhost:5500,http://127.0.0.1:5500",
        alias="CORS_ORIGINS",
    )
    cors_preview_origin: str = Field(default="", alias="CORS_PREVIEW_ORIGIN")
    session_ttl_minutes: int = Field(default=30, ge=5, le=1440, alias="SESSION_TTL_MINUTES")
    gmail_sender_email: str = Field(default="", alias="SMTP_USERNAME")
    gmail_client_id: str = Field(default="", alias="GMAIL_CLIENT_ID")
    gmail_client_secret: str = Field(default="", alias="GMAIL_CLIENT_SECRET")
    gmail_refresh_token: str = Field(default="", alias="GMAIL_REFRESH_TOKEN")
    email_test_recipient: str = Field(default="", alias="MEDFICHA_EMAIL_TEST_RECIPIENT")
    public_app_url: str = Field(default="", alias="PUBLIC_APP_URL")

    @field_validator("whatsapp_enabled", mode="before")
    @classmethod
    def parse_whatsapp_enabled(cls, value: object) -> bool:
        return value is True or value == "true"

    @property
    def whatsapp_send_allowed(self) -> bool:
        return self.app_env == "production" and self.whatsapp_enabled is True

    @property
    def allowed_origins(self) -> list[str]:
        origins = [
            origin.strip().rstrip("/")
            for origin in self.cors_origins.split(",")
            if origin.strip()
        ]
        preview_origin = self.cors_preview_origin.strip().rstrip("/")
        if preview_origin and preview_origin not in origins:
            origins.append(preview_origin)
        return origins

    @property
    def gmail_delivery_configured(self) -> bool:
        values = (
            self.gmail_sender_email,
            self.gmail_client_id,
            self.gmail_client_secret,
            self.gmail_refresh_token,
            self.email_test_recipient,
            self.public_app_url,
        )
        if not all(value.strip() for value in values):
            return False
        placeholders = ("seu_", "your_", "replace_", "placeholder")
        return not any(
            value.strip().lower().startswith(placeholders)
            for value in values[1:4]
        )


@lru_cache
def get_settings() -> Settings:
    return Settings()



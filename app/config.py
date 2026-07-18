"""
Central settings object. Everything here is read from environment variables
(via a local .env file for local dev - see .env.example - or from Vercel's
Project Settings > Environment Variables in production). Nothing secret is
ever hardcoded in this file.
"""
from functools import lru_cache

from pydantic_settings import BaseSettings, SettingsConfigDict


class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", env_file_encoding="utf-8", extra="ignore")

    # --- Environment -------------------------------------------------
    environment: str = "development"  # "development" | "production"

    # --- Database ------------------------------------------------------
    # Paste the raw connection string Render gives you (postgresql://...) -
    # it gets normalized to the asyncpg driver automatically below.
    database_url: str

    # --- Auth / JWT ------------------------------------------------------
    jwt_secret_key: str
    jwt_algorithm: str = "HS256"
    access_token_expire_minutes: int = 30
    refresh_token_expire_days: int = 7

    # --- Login brute-force protection ------------------------------------
    # NOTE: Vercel functions are stateless/serverless with no shared memory
    # between invocations, so an in-process rate limiter (e.g. slowapi's
    # default in-memory backend) would not actually work here without an
    # external store like Redis. Instead, failed-login tracking is persisted
    # on the User row in Postgres itself (see app/security.py), which is
    # correct regardless of which serverless instance handles the request.
    login_max_attempts: int = 5
    login_lockout_minutes: int = 15

    # --- CORS --------------------------------------------------------------
    # Comma-separated list of allowed frontend origins.
    cors_allowed_origins: str = "http://localhost:3000"

    # --- Attachments -------------------------------------------------------
    max_attachment_total_mb: int = 10

    # --- Email (Gmail SMTP) -------------------------------------------------
    # Sends as benyeogorosenwe@gmail.com for both the contact-form
    # autoresponder and manual admin replies. Requires a Gmail *App Password*
    # (not the account's normal login password) - see README for how to
    # generate one. Left optional so the app still boots (with email_service
    # falling back to logging) if these aren't set yet.
    smtp_username: str | None = None
    smtp_password: str | None = None
    smtp_from_name: str = "Andrew Benyeogor"

    @property
    def email_configured(self) -> bool:
        return bool(self.smtp_username and self.smtp_password)

    # --- One-time admin seed (scripts/seed_admin.py only - never used at
    # request time, so a leftover value here after seeding is harmless but
    # should still be removed/rotated once the account exists) --------------
    admin_email: str | None = None
    admin_password: str | None = None

    @property
    def async_database_url(self) -> str:
        """Render/most providers hand out `postgresql://...`; SQLAlchemy's
        async engine needs the asyncpg driver spelled out explicitly."""
        url = self.database_url
        if url.startswith("postgresql://"):
            return url.replace("postgresql://", "postgresql+asyncpg://", 1)
        if url.startswith("postgres://"):
            return url.replace("postgres://", "postgresql+asyncpg://", 1)
        return url

    @property
    def cors_origins_list(self) -> list[str]:
        return [origin.strip() for origin in self.cors_allowed_origins.split(",") if origin.strip()]

    @property
    def is_production(self) -> bool:
        return self.environment == "production"


@lru_cache
def get_settings() -> Settings:
    return Settings()

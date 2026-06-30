"""
Centralized app settings, loaded from environment variables / .env.

DATABASE_URL must use an async driver:
  - Postgres: postgresql+asyncpg://user:pass@host:port/dbname
  - SQLite (tests only): sqlite+aiosqlite:///./file.db
"""
from pathlib import Path
from pydantic_settings import BaseSettings, SettingsConfigDict

# Resolve backend/ from this file so .env is found regardless of which
# directory uvicorn is started from (library-hub/ vs library-hub/backend/).
_BACKEND_DIR = Path(__file__).resolve().parents[2]  # app/core/config.py -> backend/

_DEFAULT_DB = "postgresql+asyncpg://sumit:admin1234@localhost/mypgsql"

class Settings(BaseSettings):
    database_url: str = _DEFAULT_DB
    secret_key: str = "change-this-to-a-long-random-secret-in-production"
    cors_origins: list[str] = ["*"]
    default_loan_days: int = 14
    app_name: str = "Neighborhood Library Hub"

    # SMTP email -- leave blank to fall back to dev-mode log output
    smtp_host: str = "smtp.gmail.com"
    smtp_port: int = 587
    smtp_username: str = ""
    smtp_password: str = ""   # use Gmail App Password, not your login password
    smtp_from_email: str = ""
    smtp_from_name: str = "Neighborhood Library Hub"

    # Fast2SMS (Indian SMS gateway) -- leave blank to fall back to dev-mode log output
    fast2sms_api_key: str = ""
    # 2Factor.in (Indian OTP SMS) -- used if fast2sms_api_key is blank
    two_factor_api_key: str = ""

    # Twilio -- most reliable, handles India DLT internally, free trial $15
    twilio_account_sid: str = ""
    twilio_auth_token: str = ""
    twilio_from_number: str = ""

    model_config = SettingsConfigDict(env_file=str(_BACKEND_DIR / ".env"), extra="ignore")


settings = Settings()

import warnings

_DEFAULT_SECRET = "change-this-to-a-long-random-secret-in-production"
if settings.secret_key == _DEFAULT_SECRET:
    warnings.warn(
        "SECRET_KEY is still the default placeholder -- JWTs are insecure! "
        "Set SECRET_KEY to a long random string in your .env file before deploying.",
        stacklevel=1,
    )

if settings.database_url == _DEFAULT_DB:
    warnings.warn(
        "DATABASE_URL is using the default development credentials (sumit:admin1234). "
        "Set DATABASE_URL in your .env file before deploying.",
        stacklevel=1,
    )

"""Application configuration loaded from environment and .env."""
import os
from pathlib import Path
from dotenv import load_dotenv

BACKEND_DIR = Path(__file__).resolve().parent.parent.parent
load_dotenv(BACKEND_DIR / ".env", override=False)
load_dotenv(override=False)


def _safe_int(val: str | None, default: int) -> int:
    if val is None:
        return default
    try:
        cleaned = str(val).strip(' "\'')
        return int(cleaned) if cleaned else default
    except Exception:
        return default


def _safe_bool(val: str | None, default: bool = False) -> bool:
    if val is None:
        return default
    return str(val).strip().lower() in ("1", "true", "yes", "on")


class Settings:
    # Core app & security. Secrets have no source-code defaults.
    SECRET_KEY: str = os.getenv("SECRET_KEY", "")
    TOKEN_TTL_HOURS: int = _safe_int(os.getenv("TOKEN_TTL_HOURS", "24"), 24)
    DATABASE_URL: str = os.getenv("DATABASE_URL", "")
    FRONTEND_URL: str = os.getenv("FRONTEND_URL", "http://localhost:5173")
    RAAHI_ENVIRONMENT: str = os.getenv("RAAHI_ENVIRONMENT", "development").strip().lower()
    PRODUCTION_MODE: bool = RAAHI_ENVIRONMENT == "production"
    ALLOWED_ORIGINS: tuple[str, ...] = tuple(
        origin.strip()
        for origin in os.getenv("ALLOWED_ORIGINS", "*").split(",")
        if origin.strip()
    )

    # Google OAuth 2.0 & OpenID Connect
    GOOGLE_CLIENT_ID: str = os.getenv("GOOGLE_CLIENT_ID", "")
    GOOGLE_CLIENT_SECRET: str = os.getenv("GOOGLE_CLIENT_SECRET", "")
    GOOGLE_AUTH_REDIRECT_URI: str = os.getenv("GOOGLE_AUTH_REDIRECT_URI", "")
    GOOGLE_REDIRECT_URI: str = os.getenv("GOOGLE_REDIRECT_URI", "")

    # External interest provider settings. These are optional, never defaults with secrets.
    GEMINI_API_KEY: str = os.getenv("GEMINI_API_KEY", "")
    GEMINI_MODEL: str = os.getenv("GEMINI_MODEL", "gemini-2.5-flash")
    INSTAGRAM_CLIENT_ID: str = os.getenv("INSTAGRAM_CLIENT_ID", "")
    INSTAGRAM_CLIENT_SECRET: str = os.getenv("INSTAGRAM_CLIENT_SECRET", "")
    INSTAGRAM_REDIRECT_URI: str = os.getenv("INSTAGRAM_REDIRECT_URI", "")

    # Verification workflow. All values are operator-managed; no dev fallbacks.
    RAAHI_VERIFICATION_REVIEWER_IDS: str = os.getenv("RAAHI_VERIFICATION_REVIEWER_IDS", "")
    RAAHI_VERIFICATION_FERNET_KEY: str = os.getenv("RAAHI_VERIFICATION_FERNET_KEY", "")
    RAAHI_VERIFICATION_STORAGE_DIR: str = os.getenv(
        "RAAHI_VERIFICATION_STORAGE_DIR", "storage/private_verification"
    )

    # Email Service (SMTP)
    SMTP_HOST: str = os.getenv("SMTP_HOST", "")
    SMTP_PORT: int = _safe_int(os.getenv("SMTP_PORT", "587"), 587)
    SMTP_USER: str = os.getenv("SMTP_USER", "")
    SMTP_PASSWORD: str = os.getenv("SMTP_PASSWORD", "")
    SMTP_FROM_EMAIL: str = os.getenv("SMTP_FROM_EMAIL", "noreply@raahi.app")
    SMTP_FROM_NAME: str = os.getenv("SMTP_FROM_NAME", "Raahi Dating")
    SMTP_USE_TLS: bool = _safe_bool(os.getenv("SMTP_USE_TLS"), True)

    # Resend HTTP API (preferred on hosts that block outbound SMTP)
    RESEND_API_KEY: str = os.getenv("RESEND_API_KEY", "")

    # Brevo HTTP API (preferred on hosts that block outbound SMTP)
    BREVO_API_KEY: str = os.getenv("BREVO_API_KEY", "")

    # SMS Service (Twilio)
    TWILIO_ACCOUNT_SID: str = os.getenv("TWILIO_ACCOUNT_SID", "")
    TWILIO_AUTH_TOKEN: str = os.getenv("TWILIO_AUTH_TOKEN", "")
    TWILIO_PHONE_NUMBER: str = os.getenv("TWILIO_PHONE_NUMBER", "")


settings = Settings()

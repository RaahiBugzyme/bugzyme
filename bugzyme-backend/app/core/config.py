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

    # HTTPS transactional email; SMTP is deliberately unsupported.
    EMAIL_PROVIDER: str = os.getenv("EMAIL_PROVIDER", "brevo").strip().lower()
    BREVO_API_KEY: str = os.getenv("BREVO_API_KEY", "")
    BREVO_FROM_EMAIL: str = os.getenv("BREVO_FROM_EMAIL", "")
    BREVO_FROM_NAME: str = os.getenv("BREVO_FROM_NAME", "MaiBee")
    EMAIL_ENABLED: bool = _safe_bool(os.getenv("EMAIL_ENABLED"), True)
    EMAIL_DAILY_LIMIT: int = max(0, min(_safe_int(os.getenv("EMAIL_DAILY_LIMIT"), 100), 250))

    SMS_PROVIDER: str = os.getenv("SMS_PROVIDER", "twilio_verify").strip().lower()
    TWILIO_ACCOUNT_SID: str = os.getenv("TWILIO_ACCOUNT_SID", "")
    TWILIO_AUTH_TOKEN: str = os.getenv("TWILIO_AUTH_TOKEN", "")
    TWILIO_VERIFY_SERVICE_SID: str = os.getenv("TWILIO_VERIFY_SERVICE_SID", "")
    SMS_ENABLED: bool = _safe_bool(os.getenv("SMS_ENABLED"), False)
    SMS_REGISTRATION_ENABLED: bool = _safe_bool(os.getenv("SMS_REGISTRATION_ENABLED"), False)
    SMS_LOGIN_ENABLED: bool = _safe_bool(os.getenv("SMS_LOGIN_ENABLED"), False)
    # Required in every mode: never send to unapproved destinations.
    SMS_ALLOWED_RECIPIENTS: str = os.getenv("SMS_ALLOWED_RECIPIENTS", "")
    SMS_TRIAL_CONFIRMED: bool = _safe_bool(os.getenv("SMS_TRIAL_CONFIRMED"), False)
    SMS_DAILY_LIMIT: int = max(0, min(_safe_int(os.getenv("SMS_DAILY_LIMIT"), 10), 20))
    SMS_RESEND_COOLDOWN_SECONDS: int = max(60, min(_safe_int(os.getenv("SMS_RESEND_COOLDOWN_SECONDS"), 60), 300))


settings = Settings()

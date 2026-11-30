
import os
import sys
from pathlib import Path
from dotenv import load_dotenv

from sqlalchemy import create_engine
from sqlalchemy.engine import make_url
from sqlalchemy.orm import sessionmaker, declarative_base
from app.db_safety import validate_test_database_url

_BACKEND_DIR = Path(__file__).resolve().parent.parent
load_dotenv(_BACKEND_DIR / ".env", override=False)
load_dotenv(override=False)

_pytest_active = "pytest" in sys.modules
_test_mode = os.getenv("RAAHI_TEST_MODE") == "1"

if _pytest_active and not _test_mode:
    raise RuntimeError(
        "Pytest database access is disabled until backend/conftest.py validates "
        "TEST_DATABASE_URL. Do not set DATABASE_URL to bypass this guard."
    )

def normalize_database_url(value: str) -> str:
    """Normalize provider-style PostgreSQL URLs to the pinned psycopg2 driver."""
    cleaned = value.strip()
    if cleaned.startswith("postgres://"):
        return "postgresql+psycopg2://" + cleaned[len("postgres://"):]
    if cleaned.startswith("postgresql://"):
        return "postgresql+psycopg2://" + cleaned[len("postgresql://"):]
    return cleaned


if _test_mode:
    try:
        _test_url = validate_test_database_url(
            os.getenv("TEST_DATABASE_URL"),
            application_fingerprint=os.getenv("RAAHI_APPLICATION_DATABASE_FINGERPRINT"),
        )
    except ValueError as exc:
        raise RuntimeError(str(exc)) from exc
    DATABASE_URL = normalize_database_url(
        _test_url.render_as_string(hide_password=False)
    )
    os.environ["DATABASE_URL"] = DATABASE_URL
else:
    DATABASE_URL = normalize_database_url(os.getenv("DATABASE_URL") or "")

if not DATABASE_URL:
    raise RuntimeError("DATABASE_URL is missing from the environment")


def _env_int(name: str, default: int, minimum: int = 1) -> int:
    """Read a bounded integer setting, failing closed on malformed values."""
    raw = os.getenv(name)
    if raw is None or not raw.strip():
        return default
    try:
        value = int(raw.strip())
    except ValueError as exc:
        raise RuntimeError(f"{name} must be an integer") from exc
    if value < minimum:
        raise RuntimeError(f"{name} must be >= {minimum}")
    return value


DB_POOL_SIZE = _env_int("RAAHI_DB_POOL_SIZE", 5)
DB_MAX_OVERFLOW = _env_int("RAAHI_DB_MAX_OVERFLOW", 2, minimum=0)
DB_POOL_TIMEOUT = _env_int("RAAHI_DB_POOL_TIMEOUT", 30)


def create_database_engine(url: str):
    """Create the application engine with bounded pooling for server databases."""
    options = {
        "pool_pre_ping": True,
        "pool_recycle": 300,
    }
    try:
        backend = make_url(url).get_backend_name()
    except Exception:
        backend = ""
    if backend != "sqlite":
        options.update(
            pool_size=DB_POOL_SIZE,
            max_overflow=DB_MAX_OVERFLOW,
            pool_timeout=DB_POOL_TIMEOUT,
        )
    return create_engine(url, **options)


engine = create_database_engine(DATABASE_URL)

SessionLocal = sessionmaker(
    autocommit=False,
    autoflush=False,
    bind=engine
)

Base = declarative_base()


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()

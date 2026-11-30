"""Regression tests for the manual-deploy Neon Render blueprint."""

from pathlib import Path

import yaml


RENDER_CONFIG = Path(__file__).resolve().parent / "render.yaml"


def _load_blueprint():
    return yaml.safe_load(RENDER_CONFIG.read_text(encoding="utf-8"))


def _backend_service():
    return next(
        service
        for service in _load_blueprint()["services"]
        if service["name"] == "bugzyme-backend"
    )


def test_backend_deploys_manually_and_never_migrates_automatically():
    backend = _backend_service()
    assert backend["autoDeploy"] is False
    assert "alembic" not in backend["buildCommand"].lower()
    assert "preDeployCommand" not in backend


def test_backend_targets_neon_through_secrets_not_render_database():
    backend = _backend_service()
    env_vars = {item["key"]: item for item in backend["envVars"]}
    assert "fromDatabase" not in env_vars["DATABASE_URL"]
    assert env_vars["DATABASE_URL"]["sync"] is False
    assert "databases" not in _load_blueprint()


def test_backend_declares_required_security_environment_names():
    backend = _backend_service()
    names = {item["key"] for item in backend["envVars"]}
    required = {
        "ALLOWED_ORIGINS",
        "DATABASE_URL",
        "GEMINI_API_KEY",
        "GOOGLE_AUTH_REDIRECT_URI",
        "GOOGLE_CLIENT_ID",
        "GOOGLE_CLIENT_SECRET",
        "GROQ_API_KEY",
        "RAAHI_ENVIRONMENT",
        "RAAHI_PRODUCTION_ALEMBIC_DATABASE_URL",
        "RAAHI_PRODUCTION_DB_HOST",
        "RAAHI_PRODUCTION_DB_NAME",
        "RAAHI_PRODUCTION_DB_ROLE",
        "RAAHI_PRODUCTION_DB_USER",
        "RAAHI_PRODUCTION_MIGRATIONS",
        "RAAHI_VERIFICATION_FERNET_KEY",
        "RAAHI_VERIFICATION_REVIEWER_IDS",
        "RAAHI_VERIFICATION_STORAGE_DIR",
        "SECRET_KEY",
    }
    assert required <= names


def test_secret_env_vars_have_no_committed_values():
    backend = _backend_service()
    for item in backend["envVars"]:
        key = item["key"].upper()
        is_secret = (
            "SECRET" in key
            or "PASSWORD" in key
            or "FERNET" in key
            or key.endswith("_KEY")
            or key.endswith("_TOKEN")
        )
        if is_secret:
            assert item.get("sync") is False, key
            assert "value" not in item, key


def test_frontend_contract_environment_and_health_check_present():
    data = _load_blueprint()
    backend = _backend_service()
    assert backend["healthCheckPath"] == "/health"
    frontend = next(service for service in data["services"] if service["name"] == "bugzyme-frontend")
    env = {item["key"]: item["value"] for item in frontend["envVars"]}
    assert env["VITE_ENABLE_DEMO_MODE"] == "false"
    assert env["VITE_API_BASE_URL"].startswith("https://")


def test_blueprint_tracks_separated_backend_and_frontend_branches():
    data = _load_blueprint()
    backend = _backend_service()
    frontend = next(service for service in data["services"] if service["name"] == "bugzyme-frontend")

    assert backend["branch"] == "backend"
    assert backend["rootDir"] == "."
    assert backend["startCommand"] == "uvicorn app.main:app --host 0.0.0.0 --port $PORT"
    assert backend["buildCommand"] == "pip install -r requirements.txt"

    assert frontend["branch"] == "frontend"
    assert frontend["rootDir"] == "."
    assert frontend["staticPublishPath"] == "dist"
    assert "npm run build" in frontend["buildCommand"]

    assert {service["branch"] for service in data["services"]} == {"backend", "frontend"}
    assert {service["rootDir"] for service in data["services"]} == {"."}

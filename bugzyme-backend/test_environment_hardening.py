"""Regression tests for Phase 1 environment, config, and startup hardening."""

import inspect

import pytest
from fastapi.testclient import TestClient
from sqlalchemy.engine import URL

from app import verification_storage
from app.core import config
from app.database import normalize_database_url
from app.db_safety import validate_production_database_url


def test_database_url_scheme_is_normalized():
    assert normalize_database_url("postgres://u:p@host/db").startswith("postgresql+psycopg2://")
    assert normalize_database_url("postgresql://u:p@host/db").startswith("postgresql+psycopg2://")
    assert normalize_database_url("postgresql+psycopg2://u:p@host/db").startswith("postgresql+psycopg2://")


def _neon_url(**overrides):
    values = {
        "drivername": "postgresql+psycopg2",
        "username": "raahi_owner",
        "password": "test-only-placeholder",
        "host": "ep-raahi.us-east-1.aws.neon.tech",
        "port": 5432,
        "database": "raahi",
        "query": {"sslmode": "require"},
    }
    values.update(overrides)
    return URL.create(**values)


def test_neon_production_target_is_accepted_with_exact_identity():
    parsed = validate_production_database_url(
        _neon_url(),
        expected_host="ep-raahi.us-east-1.aws.neon.tech",
        expected_database="raahi",
        expected_username="raahi_owner",
        expected_role="raahi_owner",
    )
    assert parsed.host == "ep-raahi.us-east-1.aws.neon.tech"


@pytest.mark.parametrize(
    "candidate",
    [
        _neon_url(host="other.neon.tech"),
        _neon_url(database="other"),
        _neon_url(username="other_role"),
        _neon_url(query={"sslmode": "disable"}),
        _neon_url(query={}),
        _neon_url(drivername="postgresql"),
    ],
)
def test_neon_production_target_rejects_drift(candidate):
    with pytest.raises(ValueError):
        validate_production_database_url(
            candidate,
            expected_host="ep-raahi.us-east-1.aws.neon.tech",
            expected_database="raahi",
            expected_username="raahi_owner",
            expected_role="raahi_owner",
        )


def test_production_cors_rejects_wildcard(monkeypatch):
    from app import main

    monkeypatch.setenv("ALLOWED_ORIGINS", "*")
    with pytest.raises(RuntimeError, match="explicit frontend origins"):
        main.resolve_allowed_origins(True)


def test_development_cors_allows_explicit_local_origins(monkeypatch):
    from app import main

    monkeypatch.setenv("ALLOWED_ORIGINS", "http://localhost:5173")
    origins = main.resolve_allowed_origins(False)
    assert "http://localhost:5173" in origins
    assert "http://127.0.0.1:5173" in origins


def test_secret_key_has_no_source_code_default():
    source = inspect.getsource(config)
    assert 'os.getenv("SECRET_KEY", "")' in source


def test_verification_storage_has_no_environment_name_fallback():
    source = inspect.getsource(verification_storage)
    assert 'os.getenv("ENVIRONMENT"' not in source
    assert "RAAHI_ENVIRONMENT" not in source


def test_application_startup_performs_no_ddl(monkeypatch):
    from app import main

    def fail(*_args, **_kwargs):
        raise AssertionError("application startup attempted schema mutation")

    for helper in (
        "ensure_message_schema_columns",
        "ensure_user_profile_columns",
        "ensure_auth_schema",
    ):
        monkeypatch.setattr(main, helper, fail)
    monkeypatch.setattr(main.Base.metadata, "create_all", fail)

    with TestClient(main.app):
        pass

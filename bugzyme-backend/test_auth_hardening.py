"""Phase 3 regression tests for auth, OTP, and verification hardening."""

import inspect
import threading
import uuid
from concurrent.futures import ThreadPoolExecutor

import pytest
from fastapi.testclient import TestClient

from app import database, main, models
from app.core.config import settings
from app.services import google_auth, sms_service


def _valid_google_claims():
    from datetime import datetime, timedelta, timezone

    return {
        "iss": "https://accounts.google.com",
        "aud": "test-client-id",
        "exp": (datetime.now(timezone.utc) + timedelta(hours=1)).timestamp(),
        "email_verified": True,
        "sub": "google-subject-123",
        "email": "google-user@example.test",
        "name": "Google User",
    }


def test_google_token_verifier_has_no_mock_claims_bypass():
    parameters = inspect.signature(google_auth.verify_google_id_token).parameters
    assert "mock_claims" not in parameters
    assert "mock_claims" not in inspect.getsource(google_auth.verify_google_id_token)


def test_auth_helpers_never_create_schema_at_runtime():
    assert not hasattr(main, "_ensure_auth_verification_table")
    for helper in (main._issue_verification_code, main._verify_verification_code):
        source = inspect.getsource(helper)
        assert "_ensure_auth_verification_table" not in source
        assert "__table__.create" not in source


def test_google_claim_validation_requires_expiration_and_expected_audience():
    claims = _valid_google_claims()
    assert google_auth._validate_claims(claims, "test-client-id")["sub"] == "google-subject-123"

    missing_exp = dict(claims)
    missing_exp.pop("exp")
    with pytest.raises(ValueError, match="expiration"):
        google_auth._validate_claims(missing_exp, "test-client-id")

    with pytest.raises(ValueError, match="Audience mismatch"):
        google_auth._validate_claims(claims, "different-client-id")


def test_google_redirect_uri_is_restricted_to_configured_origins(monkeypatch):
    monkeypatch.setattr(settings, "FRONTEND_URL", "https://app.example.test")
    monkeypatch.setattr(
        settings,
        "GOOGLE_AUTH_REDIRECT_URI",
        "https://api.example.test/api/v1/auth/google/callback",
    )
    monkeypatch.setattr(settings, "GOOGLE_REDIRECT_URI", "")
    monkeypatch.setattr(settings, "PRODUCTION_MODE", False)

    frontend_callback = "https://app.example.test/auth/google/callback"
    backend_callback = "https://api.example.test/api/v1/auth/google/callback"
    assert google_auth.validate_oauth_redirect_uri(frontend_callback) == frontend_callback
    assert google_auth.validate_oauth_redirect_uri(backend_callback) == backend_callback

    with pytest.raises(ValueError, match="not configured"):
        google_auth.validate_oauth_redirect_uri("https://evil.example.test/callback")

    monkeypatch.setattr(settings, "PRODUCTION_MODE", True)
    with pytest.raises(ValueError, match="HTTPS"):
        google_auth.validate_oauth_redirect_uri("http://app.example.test/callback")


def test_google_auth_url_endpoint_rejects_unapproved_redirect(monkeypatch):
    monkeypatch.setattr(google_auth, "is_google_auth_configured", lambda: True)
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_ID", "test-client-id")
    monkeypatch.setattr(settings, "GOOGLE_CLIENT_SECRET", "test-client-secret")
    monkeypatch.setattr(settings, "FRONTEND_URL", "https://app.example.test")
    monkeypatch.setattr(settings, "GOOGLE_AUTH_REDIRECT_URI", "")
    monkeypatch.setattr(settings, "GOOGLE_REDIRECT_URI", "")
    monkeypatch.setattr(settings, "PRODUCTION_MODE", False)

    with TestClient(main.app) as client:
        response = client.get(
            "/api/v1/auth/google/url",
            params={"redirect_uri": "https://evil.example.test/callback"},
        )

    assert response.status_code == 400
    assert "not configured" in response.json()["detail"]


def test_phone_otp_delivery_failure_discards_unused_code(monkeypatch):
    db = database.SessionLocal()

    def override_db():
        yield db

    monkeypatch.setattr(sms_service, "is_sms_configured", lambda: True)

    def fail_delivery(phone_number, otp_code):
        raise RuntimeError("provider unavailable")

    monkeypatch.setattr(sms_service, "send_sms_otp", fail_delivery)
    main.app.dependency_overrides[main.get_db] = override_db
    try:
        with TestClient(main.app) as client:
            response = client.post(
                "/api/v1/auth/phone/send-otp",
                json={"phone_number": "+919876543210"},
            )
        assert response.status_code == 503
        assert "verification code" in response.json()["detail"]

        db.rollback()
        assert db.query(models.AuthVerificationCode).count() == 0
    finally:
        main.app.dependency_overrides.pop(main.get_db, None)
        db.close()


def test_otp_consumption_is_single_use_across_sessions():
    identifier = f"otp-race-{uuid.uuid4().hex}@example.test"
    code = "654321"

    issuing_db = database.SessionLocal()
    try:
        main._issue_verification_code(
            issuing_db, identifier, "password_reset_otp", code, ttl_minutes=10
        )
    finally:
        issuing_db.close()

    first_db = database.SessionLocal()
    second_db = database.SessionLocal()
    barrier = threading.Barrier(2)

    def attempt(db):
        barrier.wait()
        return main._verify_verification_code(
            db, identifier, "password_reset_otp", code
        )

    try:
        with ThreadPoolExecutor(max_workers=2) as executor:
            results = list(executor.map(attempt, (first_db, second_db)))
        assert sorted(results) == [False, True]
    finally:
        first_db.close()
        second_db.close()

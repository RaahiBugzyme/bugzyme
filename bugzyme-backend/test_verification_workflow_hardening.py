"""Phase 4 regression tests for the fail-closed verification workflow."""

import inspect
import io
import json
import re
import uuid
from datetime import timedelta
from pathlib import Path

import pytest
from cryptography.fernet import Fernet
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy.exc import IntegrityError

from app import database, main, models, verification_storage


APP_DIR = Path(__file__).resolve().parent / "app"


@pytest.fixture
def client_and_db():
    db = database.SessionLocal()

    def override_db():
        yield db

    main.app.dependency_overrides[database.get_db] = override_db
    try:
        with TestClient(main.app) as client:
            yield client, db
    finally:
        main.app.dependency_overrides.pop(database.get_db, None)
        db.close()


def _configure(monkeypatch, tmp_path, reviewer_ids=None):
    monkeypatch.setenv("RAAHI_VERIFICATION_FERNET_KEY", Fernet.generate_key().decode())
    monkeypatch.setenv("RAAHI_VERIFICATION_STORAGE_DIR", str(tmp_path))
    if reviewer_ids is None:
        monkeypatch.delenv("RAAHI_VERIFICATION_REVIEWER_IDS", raising=False)
    else:
        monkeypatch.setenv("RAAHI_VERIFICATION_REVIEWER_IDS", str(reviewer_ids))


def _create_user(client):
    suffix = uuid.uuid4().hex[:10]
    email = f"verify_{suffix}@example.com"
    registered = client.post(
        "/register",
        json={
            "username": f"verify_{suffix}",
            "email": email,
            "password": "VerificationTest123!",
        },
    )
    assert registered.status_code == 201
    user_id = registered.json()["id"]
    logged_in = client.post(
        "/login", data={"username": email, "password": "VerificationTest123!"}
    )
    assert logged_in.status_code == 200
    headers = {"Authorization": f"Bearer {logged_in.json()['access_token']}"}
    profile = client.post(
        "/api/v1/profile",
        json={
            "date_of_birth": "1995-05-15",
            "gender": "female",
            "city": "Mumbai",
            "era": "genz",
        },
        headers=headers,
    )
    assert profile.status_code == 201
    return user_id, headers


def _png_file():
    buffer = io.BytesIO()
    Image.new("RGB", (16, 16), color="blue").save(buffer, format="PNG")
    return "evidence.png", buffer.getvalue(), "image/png"


def _submit_face(client, headers):
    return client.post(
        "/api/v1/verification/face", files={"file": _png_file()}, headers=headers
    )


def _submit_id(client, headers, id_type="id_govt"):
    return client.post(
        "/api/v1/verification/id",
        data={"id_type": id_type},
        files={"file": _png_file()},
        headers=headers,
    )


def test_affiliation_and_government_can_be_pending_together(client_and_db, monkeypatch, tmp_path):
    client, db = client_and_db
    _, headers = _create_user(client)
    reviewer_id, _ = _create_user(client)
    _configure(monkeypatch, tmp_path, reviewer_ids=reviewer_id)
    college = _submit_id(client, headers, "id_college")
    assert college.status_code == 201, college.text
    government = _submit_id(client, headers, "id_govt")
    assert government.status_code == 201, government.text
    assert _submit_id(client, headers, "id_work").status_code == 409
    assert _submit_id(client, headers, "id_govt").status_code == 409


def _decide(client, reviewer_headers, verification_id, decision="approve"):
    return client.post(
        f"/api/v1/reviewer/verifications/{verification_id}/decision",
        json={"decision": decision, "reason": "Manual review documented"},
        headers=reviewer_headers,
    )


def _details(db, verification_id):
    record = db.get(models.UserVerification, verification_id)
    return json.loads(record.details_json or "{}")


def _insert_pending_record(db, user_id, verification_type):
    """Insert a reviewable record without the API's already-approved guard."""
    evidence_key = verification_storage.save_evidence(b"pending-evidence")
    record = models.UserVerification(
        user_id=user_id,
        verification_type=verification_type,
        status="pending",
        details_json=json.dumps(
            {
                "evidence_key": evidence_key,
                "content_type": "image/png",
                "sha256": "0" * 64,
            }
        ),
    )
    db.add(record)
    db.commit()
    return record


def test_missing_reviewer_configuration_fails_closed(client_and_db, monkeypatch, tmp_path):
    client, db = client_and_db
    _configure(monkeypatch, tmp_path)
    _, applicant_headers = _create_user(client)
    _, reviewer_headers = _create_user(client)

    assert verification_storage.workflow_available() is False
    assert _submit_face(client, applicant_headers).status_code == 503
    assert client.get(
        "/api/v1/reviewer/verifications", headers=reviewer_headers
    ).status_code == 503
    assert client.get(
        "/api/v1/reviewer/verifications/1/evidence", headers=reviewer_headers
    ).status_code == 503
    assert _decide(client, reviewer_headers, 1).status_code == 503
    assert db.query(models.UserVerification).count() == 0
    assert list(tmp_path.iterdir()) == []


def test_missing_encryption_key_fails_closed(client_and_db, monkeypatch, tmp_path):
    client, db = client_and_db
    monkeypatch.setenv("RAAHI_VERIFICATION_REVIEWER_IDS", "1")
    monkeypatch.setenv("RAAHI_VERIFICATION_STORAGE_DIR", str(tmp_path))
    monkeypatch.delenv("RAAHI_VERIFICATION_FERNET_KEY", raising=False)
    _, applicant_headers = _create_user(client)

    assert verification_storage.workflow_available() is False
    assert _submit_face(client, applicant_headers).status_code == 503
    assert db.query(models.UserVerification).count() == 0
    assert list(tmp_path.iterdir()) == []


def test_invalid_reviewer_configuration_fails_closed(client_and_db, monkeypatch, tmp_path):
    client, _ = client_and_db
    _configure(monkeypatch, tmp_path, reviewer_ids="not-a-user-id")
    _, headers = _create_user(client)

    assert verification_storage.workflow_available() is False
    assert _submit_face(client, headers).status_code == 503
    assert client.get(
        "/api/v1/reviewer/verifications", headers=headers
    ).status_code == 503


def test_unauthorized_reviewer_access_is_rejected(client_and_db, monkeypatch, tmp_path):
    client, _ = client_and_db
    _, applicant_headers = _create_user(client)
    reviewer_id, reviewer_headers = _create_user(client)
    _, outsider_headers = _create_user(client)
    _configure(monkeypatch, tmp_path, reviewer_ids=reviewer_id)

    submitted = _submit_face(client, applicant_headers)
    assert submitted.status_code == 201
    verification_id = submitted.json()["verification_id"]

    assert client.get(
        "/api/v1/reviewer/verifications", headers=applicant_headers
    ).status_code == 403
    assert client.get(
        f"/api/v1/reviewer/verifications/{verification_id}/evidence",
        headers=applicant_headers,
    ).status_code == 403
    assert _decide(client, applicant_headers, verification_id).status_code == 403
    assert client.get("/api/v1/reviewer/verifications").status_code == 401
    assert client.get(
        "/api/v1/reviewer/verifications", headers=reviewer_headers
    ).status_code == 200


def test_allowlisted_reviewer_cannot_review_own_request(client_and_db, monkeypatch, tmp_path):
    client, _ = client_and_db
    reviewer_id, reviewer_headers = _create_user(client)
    _configure(monkeypatch, tmp_path, reviewer_ids=reviewer_id)

    submitted = _submit_face(client, reviewer_headers)
    assert submitted.status_code == 201
    verification_id = submitted.json()["verification_id"]

    queue = client.get("/api/v1/reviewer/verifications", headers=reviewer_headers)
    assert queue.status_code == 200
    assert all(item["verification_id"] != verification_id for item in queue.json()["items"])
    assert client.get(
        f"/api/v1/reviewer/verifications/{verification_id}/evidence",
        headers=reviewer_headers,
    ).status_code == 404
    assert _decide(client, reviewer_headers, verification_id).status_code == 403


def test_approval_and_rejection_update_statuses_and_flags(client_and_db, monkeypatch, tmp_path):
    client, db = client_and_db
    applicant_id, applicant_headers = _create_user(client)
    _, reviewer_headers = _create_user(client)
    _configure(monkeypatch, tmp_path, reviewer_ids=client.get(
        "/me", headers=reviewer_headers
    ).json()["id"])

    face = _submit_face(client, applicant_headers)
    ident = _submit_id(client, applicant_headers)
    assert face.status_code == 201
    assert ident.status_code == 201

    approved = _decide(client, reviewer_headers, face.json()["verification_id"])
    assert approved.status_code == 200
    assert approved.json()["status"] == "passed"
    profile = db.query(models.UserProfile).filter_by(user_id=applicant_id).one()
    assert profile.is_face_verified is True
    assert profile.is_id_verified is False

    rejected = _decide(
        client, reviewer_headers, ident.json()["verification_id"], decision="reject"
    )
    assert rejected.status_code == 200
    assert rejected.json()["status"] == "failed"
    db.refresh(profile)
    assert profile.is_face_verified is True
    assert profile.is_id_verified is False
    assert profile.verification_status == "rejected"

    records = db.query(models.UserVerification).filter_by(user_id=applicant_id).all()
    assert {record.status for record in records} <= main.VERIFICATION_RECORD_STATUSES
    for record in records:
        evidence_key = _details(db, record.id)["evidence_key"]
        assert evidence_key is None or not (tmp_path / evidence_key).exists()


def test_multiple_id_records_recalculate_latest_decision(client_and_db, monkeypatch, tmp_path):
    client, db = client_and_db
    applicant_id, applicant_headers = _create_user(client)
    _, reviewer_headers = _create_user(client)
    _configure(monkeypatch, tmp_path, reviewer_ids=client.get(
        "/me", headers=reviewer_headers
    ).json()["id"])

    first = _submit_id(client, applicant_headers, "id_college")
    assert _decide(
        client, reviewer_headers, first.json()["verification_id"]
    ).status_code == 200
    profile = db.query(models.UserProfile).filter_by(user_id=applicant_id).one()
    assert profile.is_id_verified is True

    second = _insert_pending_record(db, applicant_id, "id_govt")
    assert _decide(
        client, reviewer_headers, second.id, "reject"
    ).status_code == 200
    db.refresh(profile)
    assert profile.is_id_verified is False

    third = _insert_pending_record(db, applicant_id, "id_work")
    assert _decide(
        client, reviewer_headers, third.id
    ).status_code == 200
    db.refresh(profile)
    assert profile.is_id_verified is True
    assert profile.verification_status == "rejected"

    face = _submit_face(client, applicant_headers)
    assert _decide(
        client, reviewer_headers, face.json()["verification_id"]
    ).status_code == 200
    db.refresh(profile)
    assert profile.is_face_verified is True
    assert profile.verification_status == "verified"


def test_cancelling_pending_request_recomputes_flags_from_final_decisions(
    client_and_db, monkeypatch, tmp_path
):
    client, db = client_and_db
    applicant_id, applicant_headers = _create_user(client)
    _, reviewer_headers = _create_user(client)
    _configure(monkeypatch, tmp_path, reviewer_ids=client.get(
        "/me", headers=reviewer_headers
    ).json()["id"])

    approved_face = _submit_face(client, applicant_headers)
    assert _decide(
        client, reviewer_headers, approved_face.json()["verification_id"]
    ).status_code == 200
    pending_face = _insert_pending_record(db, applicant_id, "face")

    cancelled = client.delete(
        f"/api/v1/verification/{pending_face.id}",
        headers=applicant_headers,
    )
    assert cancelled.status_code == 200
    assert cancelled.json()["status"] == "cancelled"
    profile = db.query(models.UserProfile).filter_by(user_id=applicant_id).one()
    db.refresh(profile)
    assert profile.is_face_verified is True
    assert profile.is_id_verified is False
    assert profile.verification_status == "unverified"
    assert db.query(models.UserVerification).filter_by(
        user_id=applicant_id, status="pending"
    ).count() == 0


def test_expiry_fails_record_clears_flags_and_deletes_evidence(client_and_db, monkeypatch, tmp_path):
    client, db = client_and_db
    applicant_id, applicant_headers = _create_user(client)
    _, reviewer_headers = _create_user(client)
    _configure(monkeypatch, tmp_path, reviewer_ids=client.get(
        "/me", headers=reviewer_headers
    ).json()["id"])

    face = _submit_face(client, applicant_headers)
    assert _decide(
        client, reviewer_headers, face.json()["verification_id"]
    ).status_code == 200
    profile = db.query(models.UserProfile).filter_by(user_id=applicant_id).one()
    assert profile.is_face_verified is True

    evidence_key = verification_storage.save_evidence(b"expired-evidence")
    stale = models.UserVerification(
        user_id=applicant_id,
        verification_type="face",
        status="pending",
        details_json=json.dumps({"evidence_key": evidence_key}),
        reviewed_at=main.utcnow()
        - timedelta(days=main.VERIFICATION_EVIDENCE_RETENTION_DAYS + 1),
    )
    db.add(stale)
    db.commit()

    response = client.get("/api/v1/verification/status", headers=applicant_headers)
    assert response.status_code == 200
    db.refresh(profile)
    db.refresh(stale)
    assert stale.status == "failed"
    assert profile.is_face_verified is False
    assert not (tmp_path / evidence_key).exists()
    assert json.loads(stale.details_json)["retention"]["action"] == "expired"


def test_private_evidence_is_never_publicly_accessible(client_and_db, monkeypatch, tmp_path):
    client, db = client_and_db
    _, applicant_headers = _create_user(client)
    _, reviewer_headers = _create_user(client)
    _configure(monkeypatch, tmp_path, reviewer_ids=client.get(
        "/me", headers=reviewer_headers
    ).json()["id"])

    submitted = _submit_face(client, applicant_headers)
    assert submitted.status_code == 201
    verification_id = submitted.json()["verification_id"]
    evidence_key = _details(db, verification_id)["evidence_key"]

    assert client.get(f"/uploads/{evidence_key}").status_code == 404
    assert client.get(f"/uploads/profiles/{evidence_key}").status_code == 404
    assert client.get(
        f"/api/v1/reviewer/verifications/{verification_id}/evidence"
    ).status_code == 401

    evidence = client.get(
        f"/api/v1/reviewer/verifications/{verification_id}/evidence",
        headers=reviewer_headers,
    )
    assert evidence.status_code == 200
    assert evidence.headers["cache-control"] == "private, no-store"
    assert evidence.headers["x-content-type-options"] == "nosniff"

    monkeypatch.setenv(
        "RAAHI_VERIFICATION_STORAGE_DIR",
        str(Path(__file__).resolve().parent / "uploads" / "private"),
    )
    with pytest.raises(verification_storage.EvidenceConfigurationError, match="public upload"):
        verification_storage.private_evidence_root()


def test_account_deletion_removes_verification_evidence(client_and_db, monkeypatch, tmp_path):
    client, db = client_and_db
    applicant_id, applicant_headers = _create_user(client)
    _, reviewer_headers = _create_user(client)
    _configure(monkeypatch, tmp_path, reviewer_ids=client.get(
        "/me", headers=reviewer_headers
    ).json()["id"])

    submitted = _submit_face(client, applicant_headers)
    assert submitted.status_code == 201
    evidence_key = _details(db, submitted.json()["verification_id"])["evidence_key"]
    evidence_file = tmp_path / evidence_key
    assert evidence_file.is_file()

    deleted = client.delete("/me", headers=applicant_headers)
    assert deleted.status_code == 200
    assert not evidence_file.exists()
    assert db.query(models.UserVerification).filter_by(user_id=applicant_id).count() == 0


def test_verification_status_vocabulary_is_enforced_in_database(client_and_db):
    client, db = client_and_db
    user_id = _create_user(client)[0]
    invalid = models.UserVerification(
        user_id=user_id,
        verification_type="face",
        status="approved",
        details_json="{}",
    )
    db.add(invalid)
    with pytest.raises(IntegrityError):
        db.commit()
    db.rollback()


def test_no_mock_verification_provider_in_production_code():
    forbidden = re.compile(
        r"(mock|fake|stub|auto[_-]?approve)[_-]?verif|verif\w*[_-]?(mock|fake|stub|auto[_-]?approve)",
        re.IGNORECASE,
    )
    offenders = []
    for source in APP_DIR.rglob("*.py"):
        if forbidden.search(source.read_text(encoding="utf-8")):
            offenders.append(str(source.relative_to(APP_DIR)))
    assert offenders == []

    for handler in (main._submit_verification_request, main.decide_verification):
        assert "mock" not in inspect.getsource(handler).lower()


def test_status_endpoint_preserves_frontend_contract(client_and_db, monkeypatch, tmp_path):
    client, _ = client_and_db
    _configure(monkeypatch, tmp_path, reviewer_ids=999999)
    _, headers = _create_user(client)

    response = client.get("/api/v1/verification/status", headers=headers)
    assert response.status_code == 200
    assert set(response.json()) == {
        "verifications",
        "current_status",
        "is_face_verified",
        "is_id_verified",
        "verification_available",
    }
    assert response.json()["current_status"] in {
        "unverified",
        "pending",
        "verified",
        "rejected",
    }

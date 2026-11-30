import io
import uuid

import pytest
from cryptography.fernet import Fernet
from PIL import Image

from fastapi.testclient import TestClient

from app import database, main, models, verification_auto, verification_storage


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
    monkeypatch.setenv("RAAHI_VERIFICATION_AUTO_APPROVE", "true")
    if reviewer_ids is None:
        monkeypatch.delenv("RAAHI_VERIFICATION_REVIEWER_IDS", raising=False)
    else:
        monkeypatch.setenv("RAAHI_VERIFICATION_REVIEWER_IDS", str(reviewer_ids))


def _create_user(client):
    suffix = uuid.uuid4().hex[:10]
    email = f"auto_{suffix}@example.com"
    registered = client.post(
        "/register",
        json={"username": f"auto_{suffix}", "email": email, "password": "password123"},
    )
    assert registered.status_code == 201
    logged_in = client.post("/login", data={"username": email, "password": "password123"})
    assert logged_in.status_code == 200
    headers = {"Authorization": f"Bearer {logged_in.json()['access_token']}"}
    profile = client.post(
        "/api/v1/profile",
        json={"date_of_birth": "1995-05-15", "gender": "female", "city": "Mumbai", "era": "genz"},
        headers=headers,
    )
    assert profile.status_code == 201
    return registered.json()["id"], headers


def test_face_auto_approval_phase1(client_and_db, monkeypatch, tmp_path):
    client, db = client_and_db
    _configure(monkeypatch, tmp_path)
    user_id, headers = _create_user(client)

    monkeypatch.setattr(
        verification_auto,
        "auto_face_decision",
        lambda content: (
            "approve",
            {
                "approved": True,
                "decision": "approve",
                "reason": "Automatic face checks passed",
                "metrics": {},
            },
        ),
    )

    buffer = io.BytesIO()
    Image.new("RGB", (32, 32), color="red").save(buffer, format="PNG")
    response = client.post(
        "/api/v1/verification/face",
        files={"file": ("face.png", buffer.getvalue(), "image/png")},
        headers=headers,
    )
    assert response.status_code == 201
    assert response.json()["status"] == "passed"

    profile = db.query(models.UserProfile).filter_by(user_id=user_id).one()
    assert profile.is_face_verified is True


def test_face_auto_rejection_phase1(client_and_db, monkeypatch, tmp_path):
    client, db = client_and_db
    _configure(monkeypatch, tmp_path)
    user_id, headers = _create_user(client)

    monkeypatch.setattr(
        verification_auto,
        "auto_face_decision",
        lambda content: (
            "reject",
            {
                "approved": False,
                "decision": "reject",
                "reason": "Expected exactly one face",
                "metrics": {},
            },
        ),
    )

    buffer = io.BytesIO()
    Image.new("RGB", (32, 32), color="red").save(buffer, format="PNG")
    response = client.post(
        "/api/v1/verification/face",
        files={"file": ("face.png", buffer.getvalue(), "image/png")},
        headers=headers,
    )
    assert response.status_code == 201
    assert response.json()["status"] == "failed"

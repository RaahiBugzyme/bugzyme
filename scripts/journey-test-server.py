"""Real local UI/API fixture server. Never selects or cleans an application DB."""
import io
import json
import os
import secrets
import sys
import threading
import uuid
from http.server import SimpleHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
BACKEND = ROOT / "bugzyme-backend"
sys.path.insert(0, str(BACKEND))
from dotenv import dotenv_values
from app.db_safety import validate_test_database_url, database_fingerprint

application_url = os.getenv("RAAHI_APPLICATION_DATABASE_URL") or dotenv_values(BACKEND / ".env").get("DATABASE_URL")
if not application_url:
    raise SystemExit("Set RAAHI_APPLICATION_DATABASE_URL to prove the test DB is separate")
target = validate_test_database_url(os.getenv("TEST_DATABASE_URL"), application_url)
os.environ.update(DATABASE_URL=target.render_as_string(hide_password=False), RAAHI_APPLICATION_DATABASE_FINGERPRINT=database_fingerprint(application_url), RAAHI_TEST_MODE="1", SECRET_KEY=secrets.token_urlsafe(48), ALLOWED_ORIGINS="http://127.0.0.1:4178")
from cryptography.fernet import Fernet
from PIL import Image
from sqlalchemy import text
from app import database, models

OUT = ROOT / "test-results/journey"
OUT.mkdir(parents=True, exist_ok=True)
os.environ.update(RAAHI_VERIFICATION_FERNET_KEY=Fernet.generate_key().decode(), RAAHI_VERIFICATION_STORAGE_DIR=str(OUT / "private"))
from app.main import create_token
from test_journey import ready

lock = database.engine.connect()
lock.execute(text("SELECT pg_advisory_lock(:key)"), {"key": 0x524154455354})
lock.commit()
models.Base.metadata.create_all(database.engine)
tag = uuid.uuid4().hex[:10]
image = io.BytesIO()
Image.new("RGB", (400, 500), (115, 64, 156)).save(image, "PNG")
(OUT / "photo.png").write_bytes(image.getvalue())
with database.SessionLocal() as db:
    assert db.execute(text("SELECT current_database()")).scalar_one() == target.database
    users = [models.User(username=f"journey_e2e_{tag}_{n}", email=f"journey_e2e_{tag}_{n}@example.test", full_name=name, hashed_password="test-token-only-account", ai_provider_processing_enabled=False) for n, name in enumerate(["Ava Test", "Mira Test", "Reviewer Test", "Super Test"])]
    db.add_all(users)
    db.commit()
    ready(db, users[1], "dating")
    ready(db, users[3], "dating")
    photo = db.query(models.ProfilePhoto).join(models.UserProfile).filter(models.UserProfile.user_id == users[1].id).one()
    db.add(models.ProfilePhotoAsset(photo_id=photo.id, filename=Path(photo.photo_url).name, mime_type="image/png", content=image.getvalue()))
    db.commit()
    os.environ["RAAHI_VERIFICATION_REVIEWER_IDS"] = str(users[2].id)
    (OUT / "fixtures.json").write_text(json.dumps({role: {"id": user.id, "token": create_token(user.id)} for role, user in zip(["member", "candidate", "reviewer", "super_candidate"], users)}))

class Frontend(SimpleHTTPRequestHandler):
    def __init__(self, *args, **kwargs):
        super().__init__(*args, directory=str(ROOT / "dist"), **kwargs)

    def do_GET(self):
        if not (ROOT / "dist" / self.path.split("?")[0].lstrip("/")).is_file():
            self.path = "/index.html"
        super().do_GET()

    def log_message(self, *args):
        pass

static = ThreadingHTTPServer(("127.0.0.1", 4178), Frontend)
threading.Thread(target=static.serve_forever, daemon=True).start()
print("Isolated fixture API http://127.0.0.1:5257; frontend http://127.0.0.1:4178. Private test fixtures are gitignored.", flush=True)
try:
    import uvicorn
    uvicorn.run("app.main:app", host="127.0.0.1", port=5257, log_level="warning")
finally:
    static.shutdown()
    lock.execute(text("SELECT pg_advisory_unlock(:key)"), {"key": 0x524154455354})
    lock.commit()
    lock.close()

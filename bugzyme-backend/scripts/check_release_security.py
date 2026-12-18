"""Offline security smoke checks. Refuse all database connections and DDL.

Run in a fresh process, never inside the PostgreSQL integration test harness.
"""
import os
from pathlib import Path
import secrets
import sys

os.environ.update(
    DATABASE_URL='postgresql+psycopg2://audit:unused@127.0.0.1:1/audit',
    SECRET_KEY=secrets.token_hex(48), RAAHI_ENVIRONMENT='development',
    ALLOWED_ORIGINS='http://localhost:5173',
)
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from sqlalchemy.engine import Engine
from sqlalchemy.schema import MetaData


def refuse_database(*args, **kwargs):
    raise AssertionError('Database access or DDL forbidden during security smoke check')


Engine.connect = refuse_database
MetaData.create_all = refuse_database

from app import main
from app.ai import provider_controls as controls
from fastapi.testclient import TestClient


def expect_exception(exception, callback):
    try:
        callback()
    except exception:
        return
    raise AssertionError(f'Expected {exception.__name__}')


with TestClient(main.app) as client:
    assert client.get('/health').json() == {'status': 'ok'}
    assert client.get('/me').status_code == 401
    assert client.get('/me', headers={'Authorization': 'Bearer invalid-test-token'}).status_code == 401
assert 'torch' not in sys.modules
os.environ['ALLOWED_ORIGINS'] = '*'
expect_exception(RuntimeError, lambda: main.resolve_allowed_origins(True))
expect_exception(controls.AIProviderConsentRequired, controls.assert_provider_consent)
enabled = [True]
with controls.provider_consent_scope(lambda: enabled[0]):
    controls.assert_provider_consent()
    enabled[0] = False
    expect_exception(controls.AIProviderConsentRequired, controls.assert_provider_consent)
controls.reset_ai_rate_limits()
for _ in range(5):
    controls.enforce_ai_rate_limit(100, 200)
expect_exception(controls.AIProviderUnavailable, lambda: controls.enforce_ai_rate_limit(100, 200))
redacted = controls.sanitize_provider_text('password: audit-fixture-token')
assert 'audit-fixture-token' not in redacted
print('Security smoke passed: health, auth rejection, CORS, consent/revocation, rate limit, redaction; no DB/DDL.')

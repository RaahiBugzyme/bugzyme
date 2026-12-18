"""Real auth routes with synthetic users; all database/provider I/O is forbidden."""
import os
from pathlib import Path
import secrets
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.update(DATABASE_URL='postgresql+psycopg2://unused:unused@127.0.0.1:1/unused',
                  SECRET_KEY=secrets.token_hex(48), RAAHI_ENVIRONMENT='production',
                  ALLOWED_ORIGINS='https://maibee-web.onrender.com',
                  AI_ENABLED='false', AI_INFERENCE_MODE='disabled', ENABLE_HEAVY_AI='false')

from sqlalchemy.engine import Engine
from sqlalchemy.schema import MetaData

def forbidden(*args, **kwargs):
    raise AssertionError('Database writes, connections and schema changes are forbidden')

Engine.connect = MetaData.create_all = forbidden
from fastapi.testclient import TestClient
from app import main, models
from app.core.config import settings
from app.services import account_security, email_service, sms_service


class LoginRuntimeTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.hashed = main.password_hash.hash('SyntheticPassword123!')

    def setUp(self):
        account_security.reset_login_rate_limits()
        self.db = Mock()
        self.db.commit.side_effect = forbidden
        self.user = models.User(id=12345, email='login@example.test', username='login_test',
                                hashed_password=self.hashed, is_online=False,
                                ai_memory_enabled=False, ai_provider_processing_enabled=False,
                                activity_status_enabled=True, auth_provider='local')
        self.db.query.return_value.filter.return_value.first.return_value = self.user
        self.db.get.return_value = self.user
        main.app.dependency_overrides[main.get_db] = lambda: self.db
        self.addCleanup(main.app.dependency_overrides.clear)
        for field, value in {'BREVO_API_KEY':'', 'BREVO_FROM_EMAIL':'', 'TWILIO_ACCOUNT_SID':'',
                             'TWILIO_AUTH_TOKEN':'', 'TWILIO_VERIFY_SERVICE_SID':'',
                             'EMAIL_ENABLED':False, 'SMS_ENABLED':False}.items():
            p = patch.object(settings, field, value); p.start(); self.addCleanup(p.stop)
        p = patch('urllib.request.urlopen', side_effect=forbidden)
        p.start(); self.addCleanup(p.stop)
        self.client = TestClient(main.app)

    def test_password_login_and_authenticated_me_without_optional_providers(self):
        result = self.client.post('/login', data={'username':' LOGIN@example.test ', 'password':'SyntheticPassword123!'})
        self.assertEqual(result.status_code, 200, result.text)
        token = result.json()['access_token']
        self.assertEqual(main.decode_token(token), self.user.id)
        response = self.client.get('/me', headers={'Authorization':'Bearer '+token})
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()['email'], self.user.email)
        self.db.commit.assert_not_called()

    def test_bad_password_is_401_without_provider_calls(self):
        result = self.client.post('/login', data={'username':self.user.email, 'password':'wrong'})
        self.assertEqual(result.status_code, 401)
        self.assertEqual(result.json()['detail'], 'Invalid email or password')

    def test_unknown_account_is_indistinguishable(self):
        self.db.query.return_value.filter.return_value.first.return_value = None
        result = self.client.post('/login', data={'username':'missing@example.test', 'password':'wrong'})
        self.assertEqual(result.status_code, 401)
        self.assertEqual(result.json()['detail'], 'Invalid email or password')

    def test_login_requires_post_and_form_encoding(self):
        self.assertEqual(self.client.get('/login').status_code, 405)
        self.assertEqual(self.client.post('/login', json={'username':self.user.email,'password':'wrong'}).status_code, 422)

    def test_optional_capabilities_fail_closed_without_blocking_health(self):
        self.assertEqual(self.client.get('/health').status_code, 200)
        caps = self.client.get('/api/v1/auth/capabilities').json()
        self.assertFalse(caps['email']); self.assertFalse(caps['sms_login'])
        self.assertFalse(caps['sms_registration'])
        self.assertFalse(email_service.is_email_configured())
        self.assertFalse(sms_service.is_sms_configured())

    def test_cors_preflight_for_production_frontend(self):
        response = self.client.options('/login', headers={'Origin':'https://maibee-web.onrender.com',
             'Access-Control-Request-Method':'POST', 'Access-Control-Request-Headers':'content-type'})
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.headers['access-control-allow-origin'], 'https://maibee-web.onrender.com')
        self.assertIn('POST', response.headers['access-control-allow-methods'])

    def test_untrusted_origin_is_not_allowed(self):
        response = self.client.options('/login', headers={'Origin':'https://untrusted.example.test',
                                                        'Access-Control-Request-Method':'POST'})
        self.assertEqual(response.status_code, 400)
        self.assertNotIn('access-control-allow-origin', response.headers)

    def test_ai_stays_paused(self):
        from app.ai.provider_controls import ai_enabled
        self.assertFalse(ai_enabled())
        self.assertNotIn('torch', sys.modules)
        self.assertNotIn('sentence_transformers', sys.modules)


if __name__ == '__main__':
    unittest.main()

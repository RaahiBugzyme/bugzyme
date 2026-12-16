"""Exercise the global AI pause with synthetic keys, no network and no database."""
import os
from pathlib import Path
import secrets
import sys
import unittest
from unittest.mock import Mock, patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.update(DATABASE_URL='postgresql+psycopg2://audit:unused@127.0.0.1:1/audit',
                  SECRET_KEY=secrets.token_hex(48), RAAHI_ENVIRONMENT='development',
                  ALLOWED_ORIGINS='http://localhost:5173')
from sqlalchemy.engine import Engine
from sqlalchemy.schema import MetaData

def refuse(*args, **kwargs):
    raise AssertionError('Database/DDL forbidden')

Engine.connect = MetaData.create_all = refuse
from app.ai import memory, extraction, provider_controls as controls
from app.ai.cloud_inference import CloudflareInference, inference_mode
from app.services.dating_ml_model.preference_interpreter import (
    GeminiPreferenceClient, GeminiProviderUnavailable, interpret_preference_request,
)


class PauseTests(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, AI_ENABLED='false', AI_INFERENCE_MODE='local',
                              ENABLE_HEAVY_AI='true', GROQ_API_KEY='synthetic-only',
                              GEMINI_API_KEY='synthetic-only', CLOUDFLARE_API_TOKEN='synthetic-only',
                              CLOUDFLARE_ACCOUNT_ID='a' * 32)
        self.env.start()
        self.addCleanup(self.env.stop)

    def test_groq_blocked_even_with_valid_consent(self):
        client = Mock()
        with self.assertRaises(controls.AIProviderUnavailable):
            controls.provider_completion(client, messages=[])
        client.chat.completions.create.assert_not_called()
        with self.assertRaises(controls.AIProviderUnavailable):
            with controls.provider_consent_scope(lambda: True):
                self.fail('Paused consent scope must not run')
        with patch.object(extraction, 'Groq') as constructor:
            with self.assertRaises(controls.AIProviderUnavailable):
                extraction.get_groq_client()
            constructor.assert_not_called()

    def test_cloud_client_and_local_models_blocked(self):
        with patch('app.ai.cloud_inference.httpx.Client') as constructor:
            with self.assertRaises(controls.AIProviderUnavailable):
                CloudflareInference()
            constructor.assert_not_called()
        self.assertEqual(inference_mode(), 'disabled')
        self.assertIsNone(memory.get_embedding_model())
        self.assertIsNone(memory.get_reranker_model())
        self.assertIsNone(memory.generate_embedding('synthetic music'))
        self.assertNotIn('torch', sys.modules)
        self.assertNotIn('sentence_transformers', sys.modules)

    def test_gemini_blocked_and_preference_parser_remains_available(self):
        with self.assertRaises(GeminiProviderUnavailable):
            GeminiPreferenceClient('synthetic-only')
        existing = object.__new__(GeminiPreferenceClient)
        existing._client = Mock()
        with self.assertRaises(GeminiProviderUnavailable):
            existing('synthetic preference')
        existing._client.models.generate_content.assert_not_called()
        fake = Mock(side_effect=AssertionError('Provider must not run'))
        result = interpret_preference_request('exclude Konkan region', ai_client=fake)
        self.assertEqual(result['status'], 'confirmation_required')
        self.assertFalse(result['confirmed'])
        fake.assert_not_called()

    def test_health_and_auth_remain_available(self):
        from app.main import app
        from fastapi.testclient import TestClient
        with TestClient(app) as client:
            self.assertEqual(client.get('/health').json(), {'status': 'ok'})
            self.assertEqual(client.get('/me').status_code, 401)

    def test_invalid_explicit_switch_fails_closed_and_pause_is_reversible(self):
        with patch.dict(os.environ, AI_ENABLED='typo'):
            self.assertFalse(controls.ai_enabled())
        with patch.dict(os.environ, AI_ENABLED='true'):
            self.assertTrue(controls.ai_enabled())
            with controls.provider_consent_scope(lambda: True):
                controls.assert_provider_consent()


if __name__ == '__main__':
    unittest.main()

"""Cloud-memory integration without a database or real network requests."""
from datetime import datetime
import os
from pathlib import Path
import secrets
import sys
from types import SimpleNamespace
import unittest
from unittest.mock import patch

os.environ.update(DATABASE_URL='postgresql+psycopg2://audit:unused@127.0.0.1:1/audit',
                  SECRET_KEY=secrets.token_hex(48), RAAHI_ENVIRONMENT='development',
                  ALLOWED_ORIGINS='http://localhost:5173')
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from sqlalchemy.engine import Engine


def refuse(*args, **kwargs):
    raise AssertionError('Database connections prohibited')


Engine.connect = refuse
from app.ai import memory
from app.ai.cloud_inference import EmbeddingBatch, EmbeddingProfile
from app.ai.provider_controls import AIProviderUnavailable, provider_consent_scope


class Query:
    def __init__(self):
        self.rows = [SimpleNamespace(id=1, user_id=42, memory_text='I enjoy music', memory_type='interest',
                                     confidence=0.9, created_at=datetime(2026, 1, 1)),
                     SimpleNamespace(id=2, user_id=42, memory_text='I enjoy gardening', memory_type='interest',
                                     confidence=0.9, created_at=datetime(2026, 1, 1))]
        self.filters = []

    def query(self, *entities):
        # Cloud mode must not construct a vector-distance query against old data.
        assert entities == (memory.UserMemory,)
        return self

    def filter(self, *conditions):
        self.filters.extend(conditions)
        assert any(condition.left.name == 'user_id' and condition.right.value == 42 for condition in conditions)
        return self

    def order_by(self, *args):
        return self

    def limit(self, count):
        assert count == 100
        return self

    def all(self):
        return self.rows


class CloudMemoryTests(unittest.TestCase):
    def setUp(self):
        self.env = patch.dict(os.environ, AI_INFERENCE_MODE='cloudflare', ENABLE_HEAVY_AI='true',
                              CLOUDFLARE_QUALITY_VALIDATED='true', CLOUDFLARE_MIN_SIMILARITY='0.5')
        self.env.start()
        self.addCleanup(self.env.stop)
        self.db = Query()

    def test_cloud_vector_is_never_written_to_legacy_column(self):
        self.assertIsNone(memory.generate_embedding('synthetic music'))
        self.assertIsNone(memory.get_embedding_model())
        self.assertIsNone(memory.get_reranker_model())
        self.assertNotIn('torch', sys.modules)
        self.assertNotIn('sentence_transformers', sys.modules)

    def test_same_profile_query_and_candidates_and_user_scope(self):
        profile = EmbeddingProfile('cloud-synthetic', 'v1', 'cls')
        vector_a, vector_b = (1.0,) + (0.0,) * 383, (0.0, 1.0) + (0.0,) * 382
        calls = []
        def embed(texts, *, scope):
            calls.append((texts, scope))
            return EmbeddingBatch(profile, (vector_a, vector_a, vector_b))
        with provider_consent_scope(lambda: True), patch.object(memory, 'get_cloud_inference', return_value=SimpleNamespace(embed=embed)):
            rows = memory.search_memories(self.db, 42, 'music')
        self.assertEqual([row['id'] for row in rows], [1])
        self.assertEqual(rows[0]['embedding_profile'], profile.identity)
        self.assertEqual(calls[0][1], 'user:42')

    def test_local_mode_also_recomputes_instead_of_trusting_untagged_vectors(self):
        vector_a, vector_b = (1.0,) + (0.0,) * 383, (0.0, 1.0) + (0.0,) * 382
        fake = SimpleNamespace(encode=lambda *args, **kwargs: [vector_a, vector_a, vector_b])
        with patch.dict(os.environ, AI_INFERENCE_MODE='local'), patch.object(memory, 'get_embedding_model', return_value=fake):
            rows = memory.search_memories(self.db, 42, 'music')
        self.assertEqual([row['id'] for row in rows], [1])

    def test_provider_outage_has_deterministic_fallback(self):
        with provider_consent_scope(lambda: True), patch.object(memory, 'get_cloud_inference', side_effect=AIProviderUnavailable('synthetic outage')):
            first = memory.search_memories(self.db, 42, 'music')
            second = memory.search_memories(self.db, 42, 'music')
        self.assertEqual(first, second)
        self.assertEqual([row['id'] for row in first], [1])

    def test_missing_consent_never_contacts_cloud(self):
        with patch.object(memory, 'get_cloud_inference') as cloud:
            result = memory.search_memories(self.db, 42, 'music')
            cloud.assert_not_called()
        self.assertEqual([row['id'] for row in result], [1])

    def test_quality_gate_and_invalid_threshold_do_not_spend_quota(self):
        for config in ({'CLOUDFLARE_QUALITY_VALIDATED': 'false'}, {'CLOUDFLARE_MIN_SIMILARITY': 'nan'}):
            with patch.dict(os.environ, config), provider_consent_scope(lambda: True), patch.object(memory, 'get_cloud_inference') as cloud:
                self.assertEqual([row['id'] for row in memory.search_memories(self.db, 42, 'music')], [1])
                cloud.assert_not_called()

    def test_rerank_outage_keeps_stable_order(self):
        candidates = [dict(id=1, memory_text='I enjoy music', similarity=0.9, _ai_scope='user:42'),
                      dict(id=2, memory_text='I play music', similarity=0.8, _ai_scope='user:42')]
        with provider_consent_scope(lambda: True), patch.object(memory, 'get_cloud_inference', side_effect=AIProviderUnavailable('synthetic')):
            result = memory.rerank_memories(candidates, 'music')
        self.assertEqual([row['id'] for row in result], [1, 2])


if __name__ == '__main__':
    unittest.main()

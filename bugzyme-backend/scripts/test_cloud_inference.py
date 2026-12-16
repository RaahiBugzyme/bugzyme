"""Offline protocol/security tests with synthetic texts and HTTP MockTransport."""
from pathlib import Path
import os
import sys
import tempfile
import unittest
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import httpx
from app.ai.cloud_inference import CloudflareInference, EmbeddingBatch, EmbeddingProfile, Quota
from app.ai.provider_controls import AIProviderConsentRequired, AIProviderUnavailable, provider_consent_scope


class CloudTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.addCleanup(self.tmp.cleanup)
        self.env = patch.dict(os.environ, {
            'CLOUDFLARE_ACCOUNT_ID': 'a' * 32, 'CLOUDFLARE_API_TOKEN': 'synthetic-placeholder',
            'CLOUDFLARE_FREE_PLAN_CONFIRMED': 'true', 'CLOUDFLARE_EMBEDDING_POOLING': 'cls',
            'CLOUDFLARE_QUOTA_PATH': str(Path(self.tmp.name) / 'quota.sqlite3'),
        })
        self.env.start()
        self.addCleanup(self.env.stop)
        self.requests = []
        self.responses = []

        def handle(request):
            import json
            self.requests.append(request)
            if self.responses:
                response = self.responses.pop(0)
                if isinstance(response, Exception):
                    raise response
                return response
            data = json.loads(request.content)
            if 'contexts' in data:
                result = {'response': [{'id': i, 'score': 1.0 / (i + 1)} for i in reversed(range(len(data['contexts'])))]}
            else:
                result = {'data': [[1.0] + [0.0] * 383 for _ in data['text']], 'pooling': data['pooling']}
            return httpx.Response(200, json={'success': True, 'result': result})

        self.http = httpx.Client(transport=httpx.MockTransport(handle))
        self.addCleanup(self.http.close)
        self.client = CloudflareInference(client=self.http, sleep=lambda _: None)

    def test_batch_cache_and_scope_isolation(self):
        with provider_consent_scope(lambda: True):
            a = self.client.embed(['synthetic music'] * 9, scope='user:1')
            self.assertEqual(len(self.requests), 2)
            self.assertEqual(a.vectors, self.client.embed(['synthetic music'] * 9, scope='user:1').vectors)
            self.assertEqual(len(self.requests), 2)
            self.client.embed(['synthetic music'], scope='user:2')
        self.assertEqual(len(self.requests), 3)

    def test_rerank_response_ids_restored_and_cached(self):
        with provider_consent_scope(lambda: True):
            result = self.client.rerank('synthetic music', ['music', 'gardening'], scope='user:1')
            self.assertEqual(result, [1.0, 0.5])
            self.assertEqual(result, self.client.rerank('synthetic music', ['music', 'gardening'], scope='user:1'))
        self.assertEqual(len(self.requests), 1)

    def test_consent_required_even_for_cache(self):
        with provider_consent_scope(lambda: True):
            self.client.embed(['synthetic'], scope='user:1')
        with self.assertRaises(AIProviderConsentRequired):
            self.client.embed(['synthetic'], scope='user:1')
        self.assertEqual(len(self.requests), 1)

    def test_free_plan_confirmation_required(self):
        with patch.dict(os.environ, CLOUDFLARE_FREE_PLAN_CONFIRMED='false'):
            with self.assertRaises(AIProviderUnavailable):
                CloudflareInference(client=self.http)
        self.assertFalse(self.requests)

    def test_bad_credentials_never_exposed(self):
        with patch.dict(os.environ, CLOUDFLARE_ACCOUNT_ID='placeholder'):
            with self.assertRaises(AIProviderUnavailable) as error:
                CloudflareInference(client=self.http)
        self.assertNotIn('synthetic-placeholder', str(error.exception))

    def test_timeout_retries_and_reserves_each_attempt(self):
        self.responses = [httpx.ReadTimeout('synthetic timeout')]
        with provider_consent_scope(lambda: True):
            self.client.embed(['synthetic'], scope='user:1')
        self.assertEqual(len(self.requests), 2)

    def test_quota_and_access_failures_never_retry_or_upgrade(self):
        for status in (401, 402, 403, 429):
            self.client.permanent_block = False
            self.client.failures = 0
            self.client.open_until = 0
            count = len(self.requests)
            self.responses = [httpx.Response(status)]
            with provider_consent_scope(lambda: True):
                with self.assertRaises(AIProviderUnavailable):
                    self.client.embed([str(status)], scope='user:1')
                with self.assertRaises(AIProviderUnavailable):
                    self.client.embed(['other'], scope='user:1')
            self.assertEqual(len(self.requests), count + 1)

    def test_repeated_failures_open_circuit(self):
        self.responses = [httpx.Response(503) for _ in range(6)]
        with provider_consent_scope(lambda: True):
            for _ in range(4):
                with self.assertRaises(AIProviderUnavailable):
                    self.client.embed(['synthetic'], scope='user:1')
        self.assertEqual(len(self.requests), 6)

    def test_daily_quota_survives_client_restart(self):
        quota = Quota(Path(self.tmp.name) / 'tiny.sqlite3', 1, 100, 10)
        quota.reserve(10)
        with self.assertRaises(AIProviderUnavailable):
            Quota(quota.path, 1, 100, 10).reserve(10)

    def test_character_and_minute_caps(self):
        for name, limits in [('chars', (10, 1, 10)), ('minute', (10, 100, 1))]:
            q = Quota(Path(self.tmp.name) / f'{name}.sqlite3', *limits)
            if name == 'minute':
                q.reserve(1)
            with self.assertRaises(AIProviderUnavailable):
                q.reserve(2)

    def test_profiles_cannot_mix_model_or_pooling(self):
        a = EmbeddingBatch(EmbeddingProfile('model-a', 'v1', 'cls'), ((1.0,) * 384,))
        for profile in (EmbeddingProfile('model-b', 'v1', 'cls'), EmbeddingProfile('model-a', 'v1', 'mean'), EmbeddingProfile('model-a', 'v2', 'cls')):
            with self.assertRaises(ValueError):
                a.similarities(EmbeddingBatch(profile, a.vectors))

    def test_malformed_vectors_rejected(self):
        for data in ([[1.0]], [[0.0] * 384], [[float('nan')] * 384]):
            self.responses = [httpx.Response(200, json={'success': True, 'result': {'data': data}})] if not any(str(x) == 'nan' for x in data[0]) else [httpx.Response(200, content=b'{"success":true,"result":{"data":[[NaN]]}}')]
            with provider_consent_scope(lambda: True):
                with self.assertRaises(AIProviderUnavailable):
                    self.client.embed(['synthetic'], scope='user:1')

    def test_pooling_mismatch_rejected(self):
        self.responses = [httpx.Response(200, json={'success': True, 'result': {'data': [[1] * 384], 'pooling': 'mean'}})]
        with provider_consent_scope(lambda: True):
            with self.assertRaises(AIProviderUnavailable):
                self.client.embed(['synthetic'], scope='user:1')

    def test_duplicate_rerank_indices_rejected(self):
        self.responses = [httpx.Response(200, json={'success': True, 'result': {'response': [{'id': 0, 'score': 1}, {'id': 0, 'score': 2}]}})]
        with provider_consent_scope(lambda: True):
            with self.assertRaises(AIProviderUnavailable):
                self.client.rerank('synthetic', ['one', 'two'], scope='user:1')

    def test_redaction_before_http_and_no_heavy_imports(self):
        with provider_consent_scope(lambda: True):
            self.client.embed(['password: fakevalue contact synthetic@example.test'], scope='user:1')
        content = self.requests[0].content
        self.assertNotIn(b'fakevalue', content)
        self.assertNotIn(b'synthetic@example.test', content)
        self.assertNotIn('torch', sys.modules)
        self.assertNotIn('sentence_transformers', sys.modules)

    def test_cache_expires(self):
        with provider_consent_scope(lambda: True):
            self.client.embed(['synthetic'], scope='user:1')
            self.client.clock = lambda: float('inf')
            self.client.embed(['synthetic'], scope='user:1')
        self.assertEqual(len(self.requests), 2)


if __name__ == '__main__':
    unittest.main()

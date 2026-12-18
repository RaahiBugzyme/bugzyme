"""Bounded Cloudflare REST inference. No local ML imports or content logging.

The provider free plan is the hard billing boundary. Local counters are an
additional guard, not a conversion from tokens/characters to provider Neurons.
"""
from collections import OrderedDict
from contextlib import closing
from dataclasses import dataclass
from datetime import datetime, timezone
from functools import lru_cache
import hashlib
import hmac
import json
import math
import os
from pathlib import Path
import re
import secrets
import sqlite3
import threading
import time

import httpx

from app.ai.provider_controls import (
    AIProviderUnavailable, ai_enabled, assert_ai_enabled, assert_provider_consent, sanitize_provider_text,
)

EMBEDDING_MODEL = '@cf/baai/bge-small-en-v1.5'
RERANKER_MODEL = '@cf/baai/bge-reranker-base'


def inference_mode():
    if not ai_enabled():
        return 'disabled'
    mode = os.getenv('AI_INFERENCE_MODE', 'local').strip().lower()
    if mode not in {'local', 'cloudflare', 'disabled'}:
        raise RuntimeError('AI_INFERENCE_MODE must be local, cloudflare or disabled')
    return mode


def _integer(name, default, maximum):
    value = int(os.getenv(name, str(default)))
    if not 1 <= value <= maximum:
        raise ValueError(f'{name} is outside its permitted range')
    return value


@dataclass(frozen=True)
class EmbeddingProfile:
    model: str
    revision: str
    pooling: str
    dimensions: int = 384
    normalization: str = 'l2'

    @property
    def identity(self):
        return hashlib.sha256(json.dumps(self.__dict__, sort_keys=True).encode()).hexdigest()


@dataclass(frozen=True)
class EmbeddingBatch:
    profile: EmbeddingProfile
    vectors: tuple[tuple[float, ...], ...]

    def __post_init__(self):
        if any(len(row) != self.profile.dimensions or any(not math.isfinite(value) for value in row) for row in self.vectors):
            raise ValueError('Embedding vectors do not match their profile')

    def similarities(self, other):
        if self.profile != other.profile or len(self.vectors) != 1:
            raise ValueError('Incompatible embedding spaces')
        return [sum(a * b for a, b in zip(self.vectors[0], row)) for row in other.vectors]


class Quota:
    """Counters only: no prompts, keys, identifiers or embeddings persisted."""
    def __init__(self, path, daily_requests, daily_chars, rpm):
        self.path, self.daily_requests, self.daily_chars, self.rpm = str(path), daily_requests, daily_chars, rpm

    def reserve(self, characters):
        now = datetime.now(timezone.utc)
        day, minute = now.strftime('%Y-%m-%d'), now.strftime('%Y-%m-%dT%H:%M')
        Path(self.path).parent.mkdir(parents=True, exist_ok=True)
        with closing(sqlite3.connect(self.path, timeout=1)) as db, db:
            db.execute('CREATE TABLE IF NOT EXISTS quota (bucket TEXT PRIMARY KEY, requests INTEGER NOT NULL, chars INTEGER NOT NULL)')
            db.execute('BEGIN IMMEDIATE')
            current = db.execute('SELECT requests, chars FROM quota WHERE bucket=?', (day,)).fetchone() or (0, 0)
            per_minute = db.execute('SELECT requests FROM quota WHERE bucket=?', (minute,)).fetchone() or (0,)
            if current[0] >= self.daily_requests or current[1] + characters > self.daily_chars or per_minute[0] >= self.rpm:
                raise AIProviderUnavailable('Cloud inference local quota reached')
            for bucket in (day, minute):
                db.execute('INSERT INTO quota VALUES (?,1,?) ON CONFLICT(bucket) DO UPDATE SET requests=requests+1, chars=chars+excluded.chars', (bucket, characters))
            db.execute('DELETE FROM quota WHERE bucket < ?', (day,))


class CloudflareInference:
    def __init__(self, *, client=None, quota=None, clock=time.monotonic, sleep=time.sleep):
        assert_ai_enabled()
        account = os.getenv('CLOUDFLARE_ACCOUNT_ID', '')
        token = os.getenv('CLOUDFLARE_API_TOKEN', '')
        if not re.fullmatch('[a-fA-F0-9]{32}', account) or not token:
            raise AIProviderUnavailable('Cloud inference credentials are not configured')
        if os.getenv('CLOUDFLARE_FREE_PLAN_CONFIRMED', 'false').lower() != 'true':
            raise AIProviderUnavailable('A verified Workers Free account is required')
        pooling = os.getenv('CLOUDFLARE_EMBEDDING_POOLING', 'cls')
        revision = os.getenv('CLOUDFLARE_EMBEDDING_REVISION', 'bge-small-en-v1.5-deployment-v1')
        if pooling not in {'mean', 'cls'} or not re.fullmatch('[A-Za-z0-9._:-]{1,100}', revision):
            raise ValueError('Invalid embedding profile configuration')
        self.profile = EmbeddingProfile(EMBEDDING_MODEL, revision, pooling)
        self.rerank_revision = os.getenv('CLOUDFLARE_RERANK_REVISION', 'bge-reranker-base-deployment-v1')
        self.url = f'https://api.cloudflare.com/client/v4/accounts/{account}/ai/run/'
        self.client = client or httpx.Client(
            headers={'Authorization': f'Bearer {token}'},
            timeout=httpx.Timeout(8, connect=3), follow_redirects=False, trust_env=False,
            limits=httpx.Limits(max_connections=2, max_keepalive_connections=2),
        )
        self.quota = quota or Quota(
            os.getenv('CLOUDFLARE_QUOTA_PATH', 'storage/ai_quota.sqlite3'),
            _integer('CLOUDFLARE_MAX_REQUESTS_PER_DAY', 200, 1000),
            _integer('CLOUDFLARE_MAX_CHARS_PER_DAY', 100000, 1000000),
            _integer('CLOUDFLARE_MAX_REQUESTS_PER_MINUTE', 10, 60),
        )
        self.batch_size = _integer('CLOUDFLARE_BATCH_SIZE', 8, 16)
        self.retries = _integer('CLOUDFLARE_MAX_ATTEMPTS', 2, 3)
        self.clock, self.sleep = clock, sleep
        self.lock = threading.Lock()
        self.slots = threading.BoundedSemaphore(2)
        self.cache = OrderedDict()
        self.salt = secrets.token_bytes(32)
        self.failures = 0
        self.open_until = 0.0
        self.permanent_block = False

    def _key(self, kind, scope, payload):
        identity = (self.profile.identity, self.rerank_revision, kind, scope, payload)
        return hmac.new(self.salt, json.dumps(identity, sort_keys=True).encode(), hashlib.sha256).digest()

    def _cached(self, key):
        with self.lock:
            item = self.cache.pop(key, None)
            if item and self.clock() - item[0] < 300:
                self.cache[key] = item
                return item[1]
        return None

    def _store(self, key, value):
        with self.lock:
            self.cache[key] = (self.clock(), value)
            while len(self.cache) > 256:
                self.cache.popitem(last=False)

    def _run(self, model, payload):
        assert_provider_consent()
        body = json.dumps(payload)
        if len(body.encode()) > 65536:
            raise AIProviderUnavailable('Inference batch too large')
        with self.lock:
            if self.permanent_block or self.clock() < self.open_until:
                raise AIProviderUnavailable('Cloud inference circuit is open')
        if not self.slots.acquire(blocking=False):
            raise AIProviderUnavailable('Cloud inference is busy')
        started = time.monotonic()
        try:
            for attempt in range(self.retries):
                assert_provider_consent()
                if time.monotonic() - started > 12:
                    raise AIProviderUnavailable('Cloud inference deadline exceeded')
                self.quota.reserve(len(body))  # Every attempted HTTP request consumes budget.
                try:
                    with self.client.stream('POST', self.url + model, json=payload) as response:
                        if response.status_code in {401, 402, 403, 429}:
                            with self.lock:
                                self.permanent_block = True  # Operator/restart required; no paid fallback.
                            raise AIProviderUnavailable('Cloud inference access or quota blocked')
                        if response.status_code >= 500:
                            raise httpx.TransportError('Provider unavailable')
                        if response.status_code != 200:
                            raise AIProviderUnavailable('Cloud inference request rejected')
                        content = bytearray()
                        for chunk in response.iter_bytes():
                            if time.monotonic() - started > 12:
                                raise AIProviderUnavailable('Cloud inference deadline exceeded')
                            content.extend(chunk)
                            if len(content) > 262144:
                                raise AIProviderUnavailable('Cloud inference response too large')
                        result = json.loads(content)
                    if not isinstance(result, dict) or result.get('success') is not True or not isinstance(result.get('result'), dict):
                        raise AIProviderUnavailable('Cloud inference response invalid')
                    with self.lock:
                        self.failures = 0
                    return result['result']
                except (httpx.TransportError, httpx.TimeoutException):
                    if attempt + 1 < self.retries:
                        self.sleep(0.2 * (attempt + 1))
            raise AIProviderUnavailable('Cloud inference unavailable')
        except (AIProviderUnavailable, ValueError, sqlite3.Error):
            with self.lock:
                self.failures += 1
                if self.failures >= 3:
                    self.open_until = self.clock() + 60
            raise AIProviderUnavailable('Cloud inference unavailable') from None
        finally:
            self.slots.release()

    @staticmethod
    def _text(text):
        if not isinstance(text, str) or not text.strip() or len(text) > 1000:
            raise AIProviderUnavailable('Inference text must contain 1–1000 characters')
        text = sanitize_provider_text(text.strip())
        text = re.sub(r'[\w.+-]+@[\w.-]+\.[A-Za-z]{2,}', '[redacted email]', text)
        text = re.sub(r'(?<!\w)\+?\d[\d ()-]{7,}\d(?!\w)', '[redacted number]', text)
        return text

    def embed(self, texts, *, scope):
        assert_provider_consent()  # Check before cache access, too.
        if not scope or not 1 <= len(texts) <= 101:
            raise AIProviderUnavailable('Invalid embedding batch scope or size')
        cleaned = [self._text(text) for text in texts]
        vectors = [None] * len(cleaned)
        pending = []
        for index, text in enumerate(cleaned):
            key = self._key('embedding', scope, text)
            vectors[index] = self._cached(key)
            if vectors[index] is None:
                pending.append((index, text, key))
        for offset in range(0, len(pending), self.batch_size):
            batch = pending[offset:offset + self.batch_size]
            result = self._run(EMBEDDING_MODEL, {'text': [row[1] for row in batch], 'pooling': self.profile.pooling})
            data = result.get('data')
            if result.get('pooling', self.profile.pooling) != self.profile.pooling or not isinstance(data, list) or len(data) != len(batch):
                raise AIProviderUnavailable('Embedding response profile/shape mismatch')
            for (index, _, key), row in zip(batch, data):
                if not isinstance(row, list) or len(row) != 384 or any(type(x) not in {int, float} or not math.isfinite(x) for x in row):
                    raise AIProviderUnavailable('Invalid embedding vector')
                norm = math.sqrt(sum(x*x for x in row))
                if norm <= 0 or not math.isfinite(norm):
                    raise AIProviderUnavailable('Invalid embedding norm')
                vectors[index] = tuple(x / norm for x in row)
                self._store(key, vectors[index])
        return EmbeddingBatch(self.profile, tuple(vectors))

    def rerank(self, query, texts, *, scope):
        assert_provider_consent()
        if not scope or not 1 <= len(texts) <= 100:
            raise AIProviderUnavailable('Invalid reranking scope or size')
        query = self._text(query)
        texts = [self._text(text) for text in texts]
        key = self._key('rerank', scope, [query, texts])
        cached = self._cached(key)
        if cached is not None:
            return list(cached)
        scores = []
        for offset in range(0, len(texts), self.batch_size):
            batch = texts[offset:offset + self.batch_size]
            result = self._run(RERANKER_MODEL, {'query': query, 'contexts': [{'text': text} for text in batch], 'top_k': len(batch)})
            rows = result.get('response')
            if not isinstance(rows, list) or len(rows) != len(batch):
                raise AIProviderUnavailable('Invalid reranking shape')
            ordered = [None] * len(batch)
            for row in rows:
                if not isinstance(row, dict):
                    raise AIProviderUnavailable('Invalid reranking result')
                index, score = row.get('id'), row.get('score')
                if type(index) is not int or not 0 <= index < len(batch) or ordered[index] is not None or type(score) not in {int, float} or not math.isfinite(score):
                    raise AIProviderUnavailable('Invalid reranking result')
                ordered[index] = float(score)
            scores.extend(ordered)
        self._store(key, tuple(scores))
        return scores


@lru_cache(maxsize=1)
def get_cloud_inference():
    return CloudflareInference()

"""Measure real API + matching + mocked cloud inference; no DB or public AI calls.

Run inside a Linux cgroup with MemoryMax=512M and MemorySwapMax=0 to validate
the free-tier envelope. Synthetic MockTransport measures client-side memory only.
"""
import json
import os
from pathlib import Path
import secrets
import sys
import tempfile
import threading
import time

os.environ.update(DATABASE_URL='postgresql+psycopg2://audit:unused@127.0.0.1:1/audit',
                  SECRET_KEY=secrets.token_hex(48), RAAHI_ENVIRONMENT='development',
                  ALLOWED_ORIGINS='http://localhost:5173', AI_INFERENCE_MODE='cloudflare',
                  ENABLE_HEAVY_AI='false', OMP_NUM_THREADS='1', MKL_NUM_THREADS='1',
                  CLOUDFLARE_ACCOUNT_ID='a' * 32, CLOUDFLARE_API_TOKEN='synthetic-placeholder',
                  CLOUDFLARE_FREE_PLAN_CONFIRMED='true')
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
import psutil

process = psutil.Process()
samples = []
checkpoints = {}
stop = threading.Event()


def sample():
    while not stop.is_set():
        samples.append(process.memory_info().rss)
        stop.wait(0.01)


def checkpoint(label):
    rss = process.memory_info().rss
    samples.append(rss)
    checkpoints[label] = round(rss / 2**20, 2)


thread = threading.Thread(target=sample, daemon=True)
thread.start()
try:
    from sqlalchemy.engine import Engine
    def refuse(*args, **kwargs):
        raise AssertionError('No database access allowed in memory probe')
    Engine.connect = refuse
    from app.main import app
    from fastapi.testclient import TestClient
    with TestClient(app) as api:
        assert api.get('/health').json() == {'status': 'ok'}
        assert api.get('/me').status_code == 401
    checkpoint('startup_health')

    # Exercise the full scientific dependency stack too, even if a particular
    # matching fixture only needs the pure-Python compatibility scorer.
    import numpy
    import scipy.linalg
    import sklearn
    import pandas
    checkpoint('scientific_stack_loaded')

    from app.services.dating_ml_model import CompatibilityModel
    from app.services.dating_ml_model.tests.fixtures import FULL_A, FULL_B
    model = CompatibilityModel()
    baseline = model.predict_pair(FULL_A, FULL_B)
    for _ in range(100):
        assert model.predict_pair(FULL_A, FULL_B) == baseline
    checkpoint('deterministic_matching')

    import httpx
    from app.ai.cloud_inference import CloudflareInference, Quota
    from app.ai.provider_controls import provider_consent_scope
    real_transport = CloudflareInference()
    real_transport.client.close()  # Exercise TLS/client setup without opening a socket.
    checkpoint('cloud_tls_client_setup')
    def handler(request):
        body = json.loads(request.content)
        if 'contexts' in body:
            result = {'response': [{'id': i, 'score': 1.0 / (i + 1)} for i in range(len(body['contexts']))]}
        else:
            result = {'data': [[1.0] + [0.0] * 383 for _ in body['text']], 'pooling': body['pooling']}
        return httpx.Response(200, json={'success': True, 'result': result})
    with tempfile.TemporaryDirectory() as tmp, httpx.Client(transport=httpx.MockTransport(handler)) as http:
        client = CloudflareInference(client=http, quota=Quota(Path(tmp) / 'quota.sqlite3', 1000, 1000000, 1000))
        with provider_consent_scope(lambda: True):
            for i in range(10):
                batch = client.embed([f'Synthetic music {i}-{j}' for j in range(16)], scope='synthetic:memory-probe')
                assert len(batch.vectors) == 16
            checkpoint('cloud_embedding_batches')
            client.rerank('synthetic music', [f'Synthetic music {i}' for i in range(100)], scope='synthetic:memory-probe')
            checkpoint('cloud_rerank_100_candidates')
    assert 'torch' not in sys.modules and 'sentence_transformers' not in sys.modules
finally:
    stop.set()
    thread.join()

result = dict(platform=sys.platform, python=sys.version.split()[0], checkpoints_mib=checkpoints,
              sampled_peak_rss_mib=round(max(samples) / 2**20, 2), heavy_imports=False,
              external_requests=0, database_connections=0)
if sys.platform == 'linux':
    import resource
    result['kernel_peak_rss_mib'] = round(resource.getrusage(resource.RUSAGE_SELF).ru_maxrss / 1024, 2)
    cgroup = Path('/proc/self/cgroup').read_text().strip().split('0::')[-1]
    root = Path('/sys/fs/cgroup') / cgroup.lstrip('/')
    result['cgroup_memory_max_bytes'] = (root / 'memory.max').read_text().strip()
    result['cgroup_swap_max_bytes'] = (root / 'memory.swap.max').read_text().strip()
    if (root / 'memory.peak').exists():
        result['cgroup_peak_mib'] = round(int((root / 'memory.peak').read_text()) / 2**20, 2)
    result['cgroup_events'] = (root / 'memory.events').read_text().strip()
print(json.dumps(result, indent=2))

"""Measure isolated startup and inference RSS. Never uses the configured database.

Run from the backend root: python scripts/profile_cpu_memory.py [--models]
Model mode downloads public Hugging Face models if not cached. Results are JSON.
Install psutil separately; it is a diagnostic dependency, not a runtime dependency.
"""
import argparse
import json
import os
from pathlib import Path
import secrets
import subprocess
import sys
import threading
import time


def worker(mode):
    import psutil

    # Set BEFORE importing dotenv/application modules. No production DB access.
    os.environ.update(DATABASE_URL='postgresql+psycopg2://audit:unused@127.0.0.1:1/audit',
                      SECRET_KEY=secrets.token_hex(48), RAAHI_ENVIRONMENT='development',
                      ALLOWED_ORIGINS='http://localhost:5173', OMP_NUM_THREADS='1',
                      MKL_NUM_THREADS='1', TOKENIZERS_PARALLELISM='false')
    # Match the full-functionality production configuration even during startup.
    os.environ['ENABLE_HEAVY_AI'] = 'true'
    os.environ.setdefault('HF_HOME', str(Path(__file__).resolve().parents[2] / '.tmp-cpu-audit' / 'hf-cache'))
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
    process = psutil.Process()
    samples = []
    private_samples = []
    stop = threading.Event()

    def sample():
        while not stop.is_set():
            info = process.memory_info()
            samples.append(info.rss)
            if hasattr(info, 'private'):
                private_samples.append(info.private)
            stop.wait(0.01)

    thread = threading.Thread(target=sample, daemon=True)
    thread.start()
    baseline = process.memory_info().rss
    checkpoints = {}
    private_checkpoints = {}

    def checkpoint(name):
        info = process.memory_info()
        samples.append(info.rss)
        checkpoints[name] = round(info.rss / 2**20, 2)
        if hasattr(info, 'private'):
            private_samples.append(info.private)
            private_checkpoints[name] = round(info.private / 2**20, 2)

    started = time.perf_counter()
    try:
        # Explicitly prevent even accidental database connections during the probe.
        from sqlalchemy.engine import Engine

        def refuse_connection(*args, **kwargs):
            raise RuntimeError('Database access prohibited during memory probe')

        Engine.connect = refuse_connection
        from app.main import app
        from fastapi.testclient import TestClient

        with TestClient(app) as client:
            assert client.get('/health').json() == {'status': 'ok'}
        assert 'torch' not in sys.modules, 'Startup unexpectedly imported torch'
        checkpoint('startup_health')
        if mode == 'models':
            os.environ['ENABLE_HEAVY_AI'] = 'true'
            from app.ai.memory import get_embedding_model, get_reranker_model

            embedding = get_embedding_model()
            checkpoint('embedding_loaded')
            vector = embedding.encode('A shared interest in music', normalize_embeddings=True)
            assert vector.shape == (384,)
            checkpoint('embedding_inference')
            reranker = get_reranker_model()
            checkpoint('reranker_loaded')
            scores = reranker.predict([('shared music', 'We both enjoy music')])
            assert len(scores) == 1
            checkpoint('reranker_inference')
    finally:
        stop.set()
        thread.join()
    peak = max(samples + [process.memory_info().rss])
    print(json.dumps(dict(mode=mode, baseline_mib=round(baseline / 2**20, 2),
                         checkpoints_mib=checkpoints, sampled_peak_mib=round(peak / 2**20, 2),
                         windows_private_commit_mib=private_checkpoints,
                         windows_peak_private_commit_mib=round(max(private_samples) / 2**20, 2) if private_samples else None,
                         elapsed_seconds=round(time.perf_counter() - started, 2),
                         platform=sys.platform, python=sys.version.split()[0])))


if __name__ == '__main__':
    parser = argparse.ArgumentParser()
    parser.add_argument('--models', action='store_true')
    parser.add_argument('--worker', choices=['startup', 'models'])
    args = parser.parse_args()
    if args.worker:
        worker(args.worker)
    else:
        for mode in (['startup', 'models'] if args.models else ['startup']):
            subprocess.run([sys.executable, __file__, '--worker', mode], check=True)

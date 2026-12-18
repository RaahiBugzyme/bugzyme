"""Exercise actual loader functions without ORM, credentials or database access."""
import ast
from concurrent.futures import ThreadPoolExecutor
import logging
import os
from pathlib import Path
import sys
import time
import types
import unittest
from unittest.mock import patch


class LoaderTests(unittest.TestCase):
    def setUp(self):
        source = Path(__file__).resolve().parents[1] / 'app/ai/memory.py'
        tree = ast.parse(source.read_text(encoding='utf-8'))
        for node in tree.body:
            if isinstance(node, ast.ImportFrom):
                self.assertNotEqual(node.module, 'sentence_transformers')
            if isinstance(node, ast.Import):
                self.assertFalse(any(n.name in {'torch', 'sentence_transformers'} for n in node.names))
        names = {'EMBEDDING_MODEL_NAME', 'RERANKER_MODEL_NAME', '_EMBEDDING_MODEL',
                 '_RERANKER_MODEL', '_MODEL_LOCK'}
        selected = [node for node in tree.body if
                    (isinstance(node, ast.ImportFrom) and node.module == 'threading') or
                    (isinstance(node, ast.Assign) and any(isinstance(t, ast.Name) and t.id in names for t in node.targets)) or
                    (isinstance(node, ast.FunctionDef) and node.name in
                     {'_is_heavy_ml_enabled', 'get_embedding_model', 'get_reranker_model'})]
        self.ns = {'os': os, 'logger': logging.getLogger('cpu-test'),
                   'inference_mode': lambda: os.getenv('AI_INFERENCE_MODE', 'local')}
        exec(compile(ast.Module(body=selected, type_ignores=[]), str(source), 'exec'), self.ns)

    def test_disabled_models_do_not_import_or_construct(self):
        with patch.dict(os.environ, ENABLE_HEAVY_AI='false'), patch.dict(sys.modules, sentence_transformers=None):
            self.assertIsNone(self.ns['get_embedding_model']())
            self.assertIsNone(self.ns['get_reranker_model']())

    def test_unset_flag_preserves_production_ai(self):
        with patch.dict(os.environ):
            os.environ.pop('ENABLE_HEAVY_AI', None)
            self.assertTrue(self.ns['_is_heavy_ml_enabled']())

    def test_cloud_mode_cannot_construct_local_models(self):
        with patch.dict(os.environ, AI_INFERENCE_MODE='cloudflare', ENABLE_HEAVY_AI='true'), patch.dict(sys.modules, sentence_transformers=None):
            self.assertIsNone(self.ns['get_embedding_model']())
            self.assertIsNone(self.ns['get_reranker_model']())

    def test_concurrent_first_requests_load_each_model_once_on_cpu(self):
        calls = []
        def constructor(name, **kwargs):
            time.sleep(0.01)
            calls.append((name, kwargs))
            return object()
        fake = types.ModuleType('sentence_transformers')
        fake.SentenceTransformer = fake.CrossEncoder = constructor
        with patch.dict(os.environ, ENABLE_HEAVY_AI='true'), patch.dict(sys.modules, sentence_transformers=fake):
            for getter in ('get_embedding_model', 'get_reranker_model'):
                with ThreadPoolExecutor(max_workers=8) as pool:
                    results = list(pool.map(lambda _: self.ns[getter](), range(16)))
                self.assertTrue(all(item is results[0] for item in results))
        self.assertEqual(len(calls), 2)
        self.assertTrue(all(kwargs == {'device': 'cpu'} for _, kwargs in calls))

    def test_failed_load_returns_none_and_retries(self):
        fake = types.ModuleType('sentence_transformers')
        def fail(*args, **kwargs):
            raise RuntimeError('offline')
        fake.SentenceTransformer = fail
        with patch.dict(os.environ, ENABLE_HEAVY_AI='true'), patch.dict(sys.modules, sentence_transformers=fake):
            self.assertIsNone(self.ns['get_embedding_model']())
            fake.SentenceTransformer = lambda *args, **kwargs: 'loaded'
            self.assertEqual(self.ns['get_embedding_model'](), 'loaded')


if __name__ == '__main__':
    unittest.main()

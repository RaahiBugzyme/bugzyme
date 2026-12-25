"""Offline tests for the exact inline workflow program; no external requests."""
import json
import unittest
from pathlib import Path
from unittest.mock import Mock, patch
import yaml

workflow = yaml.load((Path(__file__).resolve().parents[1] / '.github/workflows/maibee-uptime.yml').read_text(), Loader=yaml.BaseLoader)
program = workflow['jobs']['check']['steps'][0]['run']


class UptimeTests(unittest.TestCase):
    def setUp(self):
        self.code = {'__name__': 'workflow_test'}
        exec(compile(program, '<uptime-workflow>', 'exec'), self.code)

    def test_cold_start_retries_only_health(self):
        probe = Mock(side_effect=[(503, {}, b''), (200, {}, b'{"status":"ok"}')])
        self.code['fetch'] = probe
        with patch('time.sleep'):
            self.assertEqual(self.code['warm_backend'](), 2)
        self.assertTrue(all(call.args[0].endswith('/health') for call in probe.call_args_list))

    def test_health_configuration_error_fails_immediately(self):
        self.code['fetch'] = Mock(return_value=(404, {}, b''))
        with self.assertRaisesRegex(RuntimeError, 'HTTP 404'):
            self.code['warm_backend']()
        self.assertEqual(self.code['fetch'].call_count, 1)

    def healthy_routes(self, url, method='GET', headers=None, **kwargs):
        if url == self.code['FRONTEND']:
            return 200, {}, b'<div id="root"></div>'
        if url.endswith('/capabilities'):
            return 200, {}, json.dumps({'email': True}).encode()
        if method == 'OPTIONS':
            return 200, {'access-control-allow-origin': self.code['FRONTEND'], 'access-control-allow-methods': 'GET, POST, OPTIONS'}, b''
        return 401, {}, b''

    def test_public_probes_never_submit_mutations(self):
        self.code['fetch'] = Mock(side_effect=self.healthy_routes)
        results = self.code['check_public_routes']()
        self.assertEqual(len(results), 10)
        self.assertTrue(all(call.kwargs.get('method', 'GET') in {'GET', 'OPTIONS'} for call in self.code['fetch'].call_args_list))

    def test_recovery_cors_failure_is_detected(self):
        def probe(url, **kwargs):
            if url.endswith('/send-otp'):
                return 200, {}, b''
            return self.healthy_routes(url, **kwargs)
        self.code['fetch'] = probe
        with self.assertRaisesRegex(RuntimeError, 'CORS failed.*send-otp'):
            self.code['check_public_routes']()

    def test_broken_authentication_gate_is_detected(self):
        def probe(url, **kwargs):
            if url.endswith('/chats'):
                return 200, {}, b'[]'
            return self.healthy_routes(url, **kwargs)
        self.code['fetch'] = probe
        with self.assertRaisesRegex(RuntimeError, 'Authentication gate failed'):
            self.code['check_public_routes']()


if __name__ == '__main__':
    unittest.main()

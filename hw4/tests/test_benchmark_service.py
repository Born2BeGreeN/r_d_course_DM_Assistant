"""Offline assertions for the isolated service, accounting, and private child protocol."""
import io
import json
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace
import unittest
from unittest.mock import Mock, patch

import httpx
from starlette.requests import Request

from hw3.contracts import encode, failure
from hw4.benchmark_search import MeasuredTimings, decode_measured_result
from hw4.benchmark_client import REQUEST_ID_HEADER
from hw4.benchmark_service import BenchmarkUnavailable, _Export, _ReceiptLinks, _SnapshotSearch, loopback_url
from hw4.http_contracts import request_trace
from hw4.observability import current_trace_id, emit_span
from hw4.search_timing import ADAPTER_VERSION


class BenchmarkServiceTests(unittest.TestCase):
    def test_endpoints_are_loopback_without_credentials_or_overrides(self):
        self.assertEqual(loopback_url('http://localhost:11434', 'http'), 'http://127.0.0.1:11434')
        self.assertEqual(loopback_url('redis://[::1]:6379/0', 'redis'), 'redis://[::1]:6379/0')
        for endpoint in ('https://127.0.0.1', 'http://example.invalid',
                         'http://user@127.0.0.1', 'http://127.0.0.1/path',
                         'http://127.0.0.1/?endpoint=elsewhere', 'http://172.16.0.1'):
            with self.subTest(endpoint=endpoint), self.assertRaises(BenchmarkUnavailable):
                loopback_url(endpoint, 'http')

    def test_worker_receives_snapshot_path_without_parent_credentials(self):
        search = _SnapshotSearch(Path('synthetic-snapshot'))
        env = search.worker_environment({'PATH': 'safe-path', 'HW4_API_KEYS_JSON': 'secret',
                                        'OPENAI_API_KEY': 'secret', 'HW4_BENCH_QDRANT': 'wrong'})
        self.assertEqual(env['HW4_BENCH_QDRANT'], 'synthetic-snapshot')
        self.assertNotIn('secret', env.values())

    def test_counts_observed_feeds_without_exporting_tensor_contents(self):
        controlled = SimpleNamespace(session=Mock())
        controlled.session.run.return_value = 'same outputs'
        timings = MeasuredTimings()
        original = controlled.session
        timings.observe_session(controlled, 'rerank')
        inputs = {'attention_mask': SimpleNamespace(shape=(3, 5), sum=lambda: 12)}
        self.assertEqual(controlled.session.run(None, inputs), 'same outputs')
        original.run.assert_called_once_with(None, inputs)
        timings.stages = [('rerank', 'ok', 4500000)]
        result = failure('SETUP_REQUIRED', 'synthetic')
        raw = timings.encode_result(result)
        emit = Mock()
        self.assertEqual(result, decode_measured_result(raw, emit))
        emit.assert_called_once_with('rerank', 'ok', 4.5, onnx_calls=1, items=3, input_tokens=12)
        self.assertEqual(timings.usage, {})
        bad = encode({'adapter': ADAPTER_VERSION, 'stages': [], 'result': result,
                      'onnx_usage': {'rerank': [1, 3, 'secret']}})
        with self.assertRaisesRegex(ValueError, 'invalid_benchmark_usage'):
            decode_measured_result(bad, emit)
        self.assertEqual(1, emit.call_count)

    def test_export_only_observes_its_bound_trace(self):
        with TemporaryDirectory() as folder:
            stream = io.StringIO()
            obs = _Export(folder, stream)
            self.assertIsNone(current_trace_id())
            with obs.bind('1'*32, 'ask'):
                self.assertEqual(current_trace_id(), '1'*32)
                emit_span('budget', 'reservation_retained', 2.0, reserved_tokens=24, charged_tokens=24)
            self.assertIsNone(current_trace_id())
            row = json.loads(stream.getvalue())
            self.assertEqual((row['reserved_tokens'], row['charged_tokens']), (24, 24))


class ReceiptLinkTests(unittest.IsolatedAsyncioTestCase):
    async def test_early_failure_keeps_server_trace_and_only_the_two_safe_fields(self):
        journal = io.StringIO()
        seen = []

        async def interrupted(scope, receive, send):
            seen.append(request_trace(Request(scope)))
            raise RuntimeError('before_response_headers')

        key = 'synthetic-only-benchmark-key'
        item = 'stress-00-q01'
        app = _ReceiptLinks(interrupted, key, [{'request_id': item, 'route': 'sse'}], journal)
        transport = httpx.ASGITransport(app=app, raise_app_exceptions=False)
        async with httpx.AsyncClient(transport=transport, base_url='http://test') as client:
            headers = {REQUEST_ID_HEADER: item, 'X-Trace-ID': '0'*32, 'X-API-Key': key}
            for _ in range(3):
                response = await client.post('/v1/ask/stream', headers=headers)
                self.assertEqual(500, response.status_code)
                self.assertNotIn('x-trace-id', response.headers)
            for path, supplied in (
                    ('/v1/ask', headers),
                    ('/v1/ask/stream', {**headers, 'X-API-Key': 'other'}),
                    ('/v1/ask/stream', {**headers, REQUEST_ID_HEADER: 'synthetic-private-text'}),
                    ('/v1/ask/stream', [(REQUEST_ID_HEADER, item), *headers.items()])):
                await client.post(path, headers=supplied)
        links = [json.loads(line) for line in journal.getvalue().splitlines()]
        self.assertEqual([{'request_id': item, 'trace_id': trace} for trace in seen[:2]], links)
        self.assertNotEqual(seen[0], seen[1])
        self.assertNotIn('0'*32, seen)

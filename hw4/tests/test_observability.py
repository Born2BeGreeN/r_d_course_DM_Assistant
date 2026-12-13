import asyncio
import json
import logging
from pathlib import Path
import tempfile
import unittest
from uuid import uuid4

from hw4.audit import metadata_logs, private_io
from hw4.observability import Observability, current_outcome, emit_span, mark, set_outcome


class ObservabilityTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        directory = tempfile.TemporaryDirectory()
        self.addCleanup(directory.cleanup)
        self.now = 100.0
        self.obs = Observability(Path(directory.name), clock=lambda: self.now,
                                 wall_clock=lambda: 1790000000 + self.now)

    def record(self, stage, outcome, **kwargs):
        trace = uuid4().hex
        with self.obs.bind(trace, 'ask'):
            emit_span(stage, outcome, 11.25, **kwargs)
        return trace

    def inbox(self):
        return [json.loads(line) for line in self.obs.inbox.read_text(encoding='utf-8').splitlines()]

    def test_local_inbox_threshold_suppression_recovery_and_cooldown(self):
        self.record('model', 'ok', provider_status=200)
        for _ in range(4):
            self.record('input_guardrail', 'untrusted_input')
            self.record('model', 'provider_429', provider_status=429)
            self.record('model', 'provider_transport')
            self.record('model', 'model_call_timeout')
        self.record('model', 'provider_5xx', provider_status=502)
        self.now += 61
        recent = [self.record('model', 'provider_timeout')]
        self.now += 25
        recent.append(self.record('model', 'provider_5xx', provider_status=503))
        self.assertFalse(self.obs.inbox.exists())
        self.now += 34
        recent.append(self.record('model', 'provider_timeout'))
        alert, = self.inbox()
        self.assertEqual(alert['trace_ids'], recent)
        self.assertEqual(alert['recipient'], 'service_owner_on_call')
        self.assertEqual(alert['event'], 'firing')
        self.assertIn('provider readiness and worker/queue load', alert['first_action'])
        self.assertTrue(self.obs.snapshot()['alert']['firing'])
        self.now += 10
        last_failure = self.record('model', 'provider_5xx', provider_status=500)
        self.now += 59
        self.record('model', 'ok')
        self.assertEqual(len(self.inbox()), 1)
        self.now += 1
        control = self.record('model', 'ok')
        self.assertEqual(self.inbox()[1]['trace_ids'], [last_failure, control])
        self.assertFalse(self.obs.snapshot()['alert']['firing'])
        for _ in range(3):
            self.record('model', 'provider_timeout')
        self.assertEqual(len(self.inbox()), 2)
        self.now += 231
        for _ in range(3):
            self.record('model', 'provider_timeout')
        self.assertEqual([a['event'] for a in self.inbox()], ['firing', 'recovered', 'firing'])

    async def test_scoped_stream_markers_measure_elapsed_once_shared_with_child_task(self):
        trace = uuid4().hex
        with self.obs.bind(trace, 'stream'):
            self.now += 0.1
            mark('first_event')

            async def model():
                self.now += 0.2
                mark('first_model_content_token')
                self.now += 0.4
                mark('first_model_content_token')
                mark('first_answer_text')
                set_outcome('answer')

            await asyncio.create_task(model())
            self.assertEqual(current_outcome(), 'answer')
            emit_span('gateway', current_outcome(), 900, http_status=200)
        self.assertIsNone(current_outcome())
        spans = self.obs.trace(trace)
        self.assertEqual([s['duration_ms'] for s in spans], [100, 300, 700, 900])
        self.assertEqual(len({s['span_id'] for s in spans}), 4)
        for span in spans:
            latency = self.obs.snapshot()['latency'][span['stage']]['stream']
            self.assertEqual(latency['p50_ms'], span['duration_ms'])
        self.assertEqual(self.obs.snapshot()['traffic']['requests'], {'stream': {'answer': 1}})

    def test_export_allowlist_and_unknown_cost_or_usage_remain_unknown(self):
        marker = 'synthetic-private-content@example.invalid'
        trace = uuid4().hex
        with (self.assertLogs('hw4.spans', level='INFO') as captured, metadata_logs(),
              self.obs.bind(trace, marker), private_io()):
            emit_span('model', marker, float('nan'), provider=marker, provider_status=marker, input_tokens=12)
            emit_span('tool', 'ok', 3, tool=marker)
            emit_span(marker, 'ok', 3)
            logging.getLogger('hw4.spans').error('arbitrary %s', marker, extra={'private': marker})
        self.assertNotIn(marker, str(captured.output))
        self.assertNotIn(marker, repr(vars(captured.records[-1])))
        self.assertEqual(captured.records[-1].getMessage(), 'gateway I/O event')
        one, two = [json.loads(r.getMessage()) for r in captured.records[:-1]]
        self.assertEqual([one, two], self.obs.trace(trace))
        self.assertEqual((one['provider'], one['outcome'], one['route'], two['tool']),
                         ('unknown', 'unknown', 'other', 'unknown'))
        for key in ['provider_status', 'estimated_external_usd', 'output_tokens', 'duration_ms']:
            self.assertIsNone(one[key])
        self.record('model', 'ok', provider='ollama', input_tokens=8, output_tokens=3)
        self.record('model', 'provider_timeout', provider='ollama')
        self.record('fallback', 'provider_timeout')
        stats = self.obs.snapshot()
        self.assertEqual(stats['usage']['model_calls'], 3)
        self.assertEqual(stats['usage']['input_tokens_measured'], 20)
        self.assertEqual(stats['usage']['output_tokens_measured'], 3)
        self.assertEqual(stats['usage']['output_tokens_unknown_calls'], 2)
        self.assertEqual(stats['usage']['external_cost_unknown_calls'], 1)
        self.assertIsNone(stats['usage']['estimated_external_usd'])
        self.assertIsNone(stats['usage']['infrastructure_usd'])
        self.assertEqual(stats['errors']['provider_timeout'], 1)
        self.assertEqual(stats['errors']['provider_5xx'], 0)
        with self.assertRaisesRegex(ValueError, 'invalid_trace_id'):
            with self.obs.bind(marker, marker):
                self.fail()

    def test_unknown_http_status_cannot_create_an_upstream_page(self):
        for corrupted in (None, 503.1, 600, '503', False):
            trace = self.record('model', 'provider_5xx', provider_status=corrupted)
            span, = self.obs.trace(trace)
            self.assertIsNone(span['provider_status'])
            self.assertEqual(span['outcome'], 'provider_transport')
        self.assertEqual(self.obs.snapshot()['errors']['provider_5xx'], 0)
        self.assertFalse(self.obs.inbox.exists())

    def test_inbox_delivery_failure_retries_and_existing_inbox_rotates(self):
        self.obs.inbox.mkdir()  # A process may have lost its ability to append here.
        for _ in range(3):
            self.record('model', 'provider_5xx', provider_status=504)
        self.assertEqual(self.obs.snapshot()['alert'], {'firing': False, 'inbox_write_failures': 1})
        self.obs.inbox.rmdir()
        self.obs.inbox.write_bytes(b'0' * (256 * 1024))
        last = self.record('model', 'provider_timeout')
        self.assertTrue(self.obs.snapshot()['alert']['firing'])
        self.assertTrue(self.obs.inbox.with_suffix('.jsonl.1').is_file())
        self.assertEqual(self.inbox()[0]['trace_ids'][-1], last)

    def test_all_four_signals_with_explicit_no_evidence_denominator(self):
        trace = uuid4().hex
        with self.obs.bind(trace, 'ask'):
            for n in range(1, 21):
                emit_span('gateway', 'ok', n, http_status=200)
            emit_span('input_guardrail', 'untrusted_input', 0.5)
            emit_span('output_guardrail', 'blocked', 0.5)
        self.record('gateway', 'rate_limited', http_status=429)
        self.record('model', 'provider_429', provider_status=429)
        self.record('model', 'cancelled')
        with self.obs.bind(uuid4().hex, 'stream'):
            emit_span('gateway', 'model_call_timeout', 500, http_status=200)
        self.record('output_guardrail', 'validated')
        self.record('output_guardrail', 'no_evidence')
        self.record('output_guardrail', 'abstain')
        self.record('job', 'succeeded')
        self.obs.active('jobs', 1)
        self.obs.gauge('jobs_capacity', 2)
        stats = self.obs.snapshot()
        self.assertEqual(stats['errors']['gateway_429'], 1)
        self.assertEqual(stats['errors']['provider_429'], 1)
        self.assertEqual(stats['errors']['model_call_timeout'], 1)
        self.assertEqual(stats['errors']['guardrail_blocks'], 1)
        self.assertEqual(stats['saturation'], {'jobs': 1, 'requests': 0, 'jobs_capacity': 2})
        self.assertEqual(stats['no_evidence'], {'numerator': 1, 'denominator': 2, 'fraction': 0.5})
        self.assertEqual(stats['traffic']['jobs'], {'succeeded': 1})
        hist = stats['latency']['gateway']['ask']
        self.assertEqual((hist['p50_ms'], hist['p95_ms'], hist['samples']), (11, 19, 21))
        self.assertNotIn(trace, json.dumps(stats))

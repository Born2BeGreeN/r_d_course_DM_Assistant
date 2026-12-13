"""Offline arithmetic and trace-join contracts. These fixture timings are never benchmark evidence."""
from itertools import count
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest

from hw4.benchmark_report import aggregate, write_report


WORKLOAD = {'warm_rounds': 3, 'cold_query_id': 'q01', 'questions': [{'id': f'q{i:02d}'} for i in range(1, 21)]}
LOCAL = {'mode': 'local', 'model_id': 'qwen3-hw4-instruct:4b'}
MODEL = 'gpt-4o-mini-2024-07-18'
TARIFF = {'model_id': MODEL, 'currency': 'USD', 'source_url': 'https://developers.openai.com/api/docs/models/gpt-4o-mini',
          'verified_date': '2026-12-13', 'input_per_million': '0.15', 'cached_input_per_million': '0.075',
          'output_per_million': '0.60'}
PAID = {'mode': 'paid', 'model_id': MODEL, 'tariffs': [TARIFF], 'status': 'COMPLETE'}


class BenchmarkReporting(unittest.TestCase):
    def setUp(self):
        self.serial = count(100)

    def span(self, trace, stage, outcome='ok', **attrs):
        return {'trace_id': f'{trace:032x}', 'span_id': f'{next(self.serial):032x}', 'stage': stage,
                'outcome': outcome, 'route': 'stream', 'duration_ms': 2, **attrs}

    def client(self, n, *, phase='warm', route='sse', status='answer', duration=10):
        round_id = 1 if phase == 'warm' else 0
        return {'query_id': f'q{n:02d}', 'request_id': f'{phase}-{round_id:02d}-q{n:02d}', 'round': round_id,
                'phase': phase, 'route': route, 'trace_id': f'{n:032x}', 'terminal': 'result', 'e2e_ms': duration,
                'status': status, 'ttft_ms': duration-1, 'client_attempts': 1}

    def test_cold_stress_out_of_order_traces_retries_unknown_and_failed_latencies(self):
        reqs = [self.client(1, phase='cold'), self.client(2, status='abstain'), self.client(3, route='json', duration=55),
                {**self.client(4, duration=1000), 'status': 'error', 'error': 'client_timeout',
                 'trace_id': None, 'terminal': 'incomplete', 'timed_out': True}, self.client(5, phase='stress')]
        retry = self.span(2, 'model', provider='ollama', input_tokens=7, output_tokens=2, is_retry=True,
                          provider_first_content_ms=3)
        spans = [retry, self.span(2, 'model', provider='ollama', input_tokens=5, output_tokens=None),
                 self.span(2, 'cache', 'cache_miss'), self.span(2, 'tool_attempt', tool='search_adventure', is_retry=True),
                 self.span(2, 'budget', 'reservation_retained', reserved_tokens=128, charged_tokens=128),
                 self.span(2, 'rerank', input_tokens=8, items=2, onnx_calls=1),
                 self.span(2, 'gateway'), self.span(3, 'gateway'), self.span(3, 'cache', 'cache_hit'),
                 self.span(42, 'model', provider='ollama', input_tokens=1, output_tokens=2), retry]
        rows, report = aggregate(reqs, reversed(spans), LOCAL, WORKLOAD)
        warm = report['groups']['warm']
        self.assertEqual(3, warm['latency']['ttft_ms']['eligible_requests'])
        self.assertEqual((1, 2), tuple(warm['latency']['ttft_ms'][k] for k in ('measured','na')))
        self.assertEqual(55, warm['latency']['e2e_ms']['p50_ms'])
        self.assertEqual(1000, warm['latency']['failed_e2e_ms']['p99_ms'])
        self.assertEqual(0, warm['latency']['sse_factual_answer_ttft_ms']['measured'])
        self.assertEqual(1, report['groups']['stress']['attempted'])
        self.assertEqual(2, rows[1]['observed_attempts']['model'])
        self.assertEqual(1, rows[1]['observed_attempts']['model_retry'])
        self.assertEqual(3, warm['latency']['provider_call_first_content_ms']['p50_ms'])
        self.assertEqual(1, rows[1]['observed_attempts']['tool_retry'])
        self.assertEqual(0, rows[2]['observed_attempts']['model'])
        self.assertEqual('unmatched', rows[3]['trace_coverage'])
        self.assertEqual(1, report['trace_reconciliation']['orphan_observed_model_attempts'])
        self.assertEqual(1, report['trace_reconciliation']['duplicate_log_spans_ignored'])
        metering = report['cost']
        self.assertEqual(13, metering['usage']['input_tokens_measured'])
        self.assertEqual(1, metering['usage']['output_tokens_unknown_calls'])
        self.assertEqual(128, metering['usage']['retained_tokens_known'])
        self.assertEqual(8, metering['serving_components']['rerank']['input_tokens_measured'])
        self.assertEqual(0, metering['serving_external_usd_per_1000'])
        self.assertIsNone(metering['infra_cost_usd'])

    def test_paid_cached_input_billed_once_unreturned_usage_and_lost_settlement(self):
        rows = [self.client(1), self.client(2)]
        spans = [self.span(i, 'model', provider='openai') for i in (1, 2)] + [self.span(i, 'gateway') for i in (1, 2)]
        reservations = [{'trace_id': rows[i]['trace_id'], 'call_id': f'{i+1:032x}', 'component': 'model', 'model_id': MODEL,
                         'reserved_nano_usd': 2_000_000} for i in range(2)]
        # $0.15/M for 60 uncached + $0.075/M for 40 cached + $0.60/M for 8 generated = 16800 nano-USD.
        bill = {**reservations[0], 'input_tokens': 100, 'cached_input_tokens': 40, 'output_tokens': 8,
                'charge_nano_usd': 16800, 'retained_nano_usd': 0}
        _, report = aggregate(rows, spans, PAID, WORKLOAD, [bill], reservations)
        cost = report['cost']
        self.assertAlmostEqual(.0000168, cost['serving_external_usd_known_subtotal'])
        self.assertIsNone(cost['serving_external_usd_per_1000'])
        self.assertEqual(2_000_000, cost['unacknowledged_paid_reservation_ceiling_nano_usd'])
        unknown = {**reservations[1], 'charge_nano_usd': None, 'retained_nano_usd': 2_000_000}
        _, partial = aggregate(rows, spans, PAID, WORKLOAD, [bill, unknown], reservations)
        self.assertEqual(2_000_000, partial['cost']['paid_retained_nano_usd_known'])
        _, measured = aggregate(rows, spans, PAID, WORKLOAD, [bill, {**bill, **reservations[1]}], reservations)
        self.assertAlmostEqual(.0168, measured['cost']['serving_external_usd_per_1000'])
        self.assertEqual(80, measured['cost']['serving_components']['model']['cached_input_tokens_measured'])
        self.assertEqual(0, measured['cost']['evaluation_only_judge']['executions'])
        with self.assertRaisesRegex(ValueError, 'measured_charge'):
            aggregate(rows, spans, PAID, WORKLOAD, [{**bill, 'charge_nano_usd': 19800}], reservations)
        # Output can be measured even if the cached-input split was lost.
        _, partial = aggregate(rows, spans, PAID, WORKLOAD, [bill, {**unknown, 'input_tokens': 100, 'output_tokens': 3}], reservations)
        self.assertAlmostEqual(.0000186, partial['cost']['serving_external_usd_known_subtotal'])
        self.assertIsNone(partial['cost']['serving_external_usd_total'])
        unsent = {**reservations[1], 'dispatched':False, 'charge_nano_usd':0, 'retained_nano_usd':0}
        _, local_cancel = aggregate(rows, spans, PAID, WORKLOAD, [bill, bill, unsent], reservations)
        self.assertAlmostEqual(.0084, local_cancel['cost']['serving_external_usd_per_1000'])
        self.assertEqual(1, local_cancel['cost']['known_before_dispatch_cancellations'])

    def test_response_lost_after_admission_uses_only_unambiguous_server_receipt(self):
        row = self.client(1)
        link = {k: row[k] for k in ('request_id', 'trace_id')}
        spans = [self.span(1, 'gateway', 'request_cancelled')]
        failed = {**row, 'status': 'error', 'error':'http_error', 'http_status':500, 'terminal':'error', 'trace_id':None}
        rows, report = aggregate([failed], spans, LOCAL, WORKLOAD, receipt_links=[link])
        self.assertEqual(('server_receipt', link['trace_id'], 'http_error'),
                         tuple(rows[0][k] for k in ('trace_id_source','trace_id','error')))
        self.assertEqual(1, report['trace_reconciliation']['matched'])
        with self.assertRaisesRegex(ValueError, 'invalid_benchmark_receipt_link'):
            aggregate([failed], spans, LOCAL, WORKLOAD, receipt_links=[link, link])
        with self.assertRaisesRegex(ValueError, 'conflicting_server_trace'):
            aggregate([row], spans, LOCAL, WORKLOAD, receipt_links=[{**link, 'trace_id':'f'*32}])

    def test_missing_dependencies_and_scrubbed_records(self):
        with TemporaryDirectory() as directory:
            path = Path(directory)
            (path/'manifest.json').write_text(json.dumps(LOCAL))
            (path/'workload.json').write_text(json.dumps(WORKLOAD))
            report = write_report(path)
            self.assertEqual((0, 81, False), (report['attempted'], report['expected'], report['workload_complete']))
            self.assertIsNone(report['cost']['serving_external_usd_per_1000'])
            canary = 'DO_NOT_EXPORT_EXCERPT'
            (path/'requests.jsonl').write_text(json.dumps({**self.client(1), 'answer':canary, 'error':canary}))
            (path/'spans.jsonl').write_text(json.dumps(self.span(1, 'tool', tool=canary, content=canary)))
            write_report(path)
            self.assertNotIn(canary, (path/'records.jsonl').read_text() + (path/'summary.json').read_text())

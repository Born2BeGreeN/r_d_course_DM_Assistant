"""Offline protocol/clock controls. Real benchmark measurements use the loopback API."""
import asyncio
import json
from unittest import IsolatedAsyncioTestCase
from unittest.mock import patch

import httpx

from hw4.benchmark_client import REQUEST_ID_HEADER, load_workload, measure_request, planned_requests, run_workload


TRACE = '7' * 32
CANARY = 'synthetic answer body, never in records'
ANSWER = {'status': 'abstain', 'answer': CANARY, 'sources': [], 'response_id': '8' * 32, 'trace_id': TRACE}
ITEM = {'request_id': 'warm-01-q01', 'query_id': 'q01', 'route': 'sse', 'round': 1,
        'phase': 'warm', 'wave': 0, 'client': 0}


def frame(name, data):
    return ('event: ' + name + '\r\ndata: ' + json.dumps(data) + '\r\n\r\n').encode()


class TimedChunks(httpx.AsyncByteStream):
    def __init__(self, clock, chunks, end=0):
        self.clock, self.chunks, self.end = clock, chunks, end

    async def __aiter__(self):
        for milliseconds, chunk in self.chunks:
            self.clock[0] += milliseconds / 1000
            if isinstance(chunk, Exception):
                raise chunk
            yield chunk
        self.clock[0] += self.end / 1000


class BenchmarkClientTests(IsolatedAsyncioTestCase):
    async def measure(self, chunks, *, status=200, route='sse', media='text/event-stream', end=0):
        clock = [0.]
        def peer(request):
            self.assertEqual({'mode':'public_lookup','question':'synthetic question'}, json.loads(request.content))
            self.assertEqual(ITEM['request_id'], request.headers[REQUEST_ID_HEADER])
            clock[0] += .002
            return httpx.Response(status, headers={'content-type': media, 'x-trace-id': TRACE},
                                  stream=TimedChunks(clock, chunks, end))
        async with httpx.AsyncClient(base_url='http://test', transport=httpx.MockTransport(peer)) as client:
            return await measure_request(client, {**ITEM, 'route': route}, 'synthetic question', clock=lambda: clock[0])

    async def test_visible_ttft_after_full_dispatched_result_and_distinct_clocks(self):
        answer = frame('result', ANSWER)
        row = await self.measure([
            (3, b': heartbeat\r\n\r\n'),
            (5, frame('progress', {'stage':'accepted', 'trace_id':TRACE})),
            (20, frame('progress', {'stage':'first_model_content_token', 'trace_id':TRACE})),
            (50, answer[:-4]), (10, answer[-4:])], end=15)
        self.assertEqual((10, 30, 90, 90, 105),
                         tuple(row[k] for k in ('first_event_ms','provider_content_event_ms','ttft_ms',
                                                'terminal_ms','e2e_ms')))
        self.assertEqual(('abstain', 'result', None, TRACE),
                         tuple(row[k] for k in ('status', 'terminal', 'error', 'trace_id')))
        self.assertNotIn(CANARY, json.dumps(row))

    async def test_json_and_whitespace_have_no_visible_ttft(self):
        row = await self.measure([(10, json.dumps(ANSWER).encode())], route='json', media='application/json', end=4)
        self.assertEqual((16, None, None), tuple(row[k] for k in ('e2e_ms', 'first_event_ms', 'ttft_ms')))
        empty = await self.measure([(3, frame('result', {**ANSWER, 'answer': '   '}))])
        self.assertEqual('result', empty['terminal'])
        self.assertIsNone(empty['ttft_ms'])

    async def test_503_before_or_after_headers_keeps_error_latency_and_unknown_ttft(self):
        error = {'error':'provider_timeout', 'http_status':503, 'trace_id':TRACE}
        for route, media, status, chunk in [('json', 'application/json', 503, json.dumps(error).encode()),
                                             ('sse', 'text/event-stream', 200, frame('error', error))]:
            with self.subTest(route=route):
                row = await self.measure([(31, chunk)], route=route, media=media, status=status)
                self.assertEqual((33, status, 503, 'provider_timeout', 'error', None, True, 1),
                                 tuple(row[k] for k in ('e2e_ms', 'http_status', 'terminal_http_status', 'error',
                                                        'terminal', 'ttft_ms', 'timed_out','client_attempts')))

    async def test_truncation_duplicate_terminal_and_transport_timeout_hide_sensitive_fields(self):
        cases = [([frame('progress', {'stage':'accepted','trace_id':TRACE})], 'client_protocol'),
                 ([frame('result', ANSWER), frame('result', ANSWER)], 'client_protocol'),
                 ([frame('error', {'error': CANARY, 'http_status':502, 'trace_id':TRACE})], 'client_protocol'),
                 ([httpx.ReadTimeout(CANARY)], 'client_timeout')]
        for chunks, error in cases:
            with self.subTest(error=error):
                row = await self.measure([(13, chunk) for chunk in chunks])
                self.assertEqual((None, 'incomplete', error),
                                 tuple(row[k] for k in ('ttft_ms','terminal','error')))
                self.assertGreaterEqual(row['e2e_ms'], 15)
                self.assertNotIn(CANARY, json.dumps(row))

    async def test_frozen_plan_shared_warm_connections_and_twenty_independent_stress_clients(self):
        workload = load_workload()
        plan = planned_requests(workload)
        self.assertEqual(plan, planned_requests(load_workload()))
        self.assertEqual(81, len({r['request_id'] for r in plan}))
        warm = [r for r in plan if r['phase'] == 'warm']
        self.assertEqual(60, len(warm))
        for number in (1, 2, 3):
            items = [r for r in warm if r['round'] == number]
            self.assertEqual(20, len({r['query_id'] for r in items}))
            self.assertEqual(10, sum(r['route'] == 'json' for r in items))
        keyed = {}
        active = 0
        peak = 0

        async def controlled_request(client, item, question, timeout):
            nonlocal active, peak
            if item['phase'] == 'stress':
                keyed[id(client)] = client.headers['x-api-key']
            active += 1
            peak = max(active, peak)
            await asyncio.sleep(0)
            active -= 1
            return item.copy()

        keys = ['synthetic-benchmark-key-' + str(i) for i in range(20)]
        journal = []
        with patch('hw4.benchmark_client.measure_request', controlled_request):
            rows = await run_workload('http://127.0.0.1:12345', 'synthetic-warm-key',
                                      workload=workload, on_record=journal.append, stress_keys=keys)
        self.assertEqual(81, len(rows))
        self.assertEqual(journal, rows)
        self.assertEqual(20, peak)
        self.assertEqual(20, len(keyed))
        self.assertEqual(set(keys), set(keyed.values()))

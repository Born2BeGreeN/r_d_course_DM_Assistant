"""Operations contract across real ASGI, native Ollama I/O and Redis Lua, with offline peers."""
import asyncio
from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import time
from types import SimpleNamespace
import unittest
from unittest.mock import patch

import fakeredis
import httpx

from hw4.api import Settings, create_app
from hw4.gateway import get_controls
from hw4.http_contracts import Grant
from hw4.observability import Observability
from hw4.provider import OllamaModel
from hw4.redis_controls import ControlsUnavailable, RedisControls
from hw4.tests.test_jobs_api import BRIEF, ControlledModel, KEY_A, KEY_B, PublicRetrieval
from hw4.tests.model_override import override_model
from hw4.tests.test_privacy_gateway import CASES


class OperationsApiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.settings = Settings(api_keys={KEY_A: Grant('synthetic-demo'), KEY_B: Grant('ops', can_observe=True)},
                                 state_dir=Path(self.temp.name), daily_tokens=500000)
        self.offset = 0
        self.obs = Observability(self.settings.state_dir, clock=lambda: time.perf_counter()+self.offset)
        self.enterContext(patch('hw4.api.Observability', return_value=self.obs))
        self.fault = None
        self.requests = 0
        self.control = ControlledModel()

        async def provider(request):
            self.requests += 1
            if self.fault == 'timeout':
                raise httpx.ReadTimeout('private transport detail')
            if self.fault:
                return httpx.Response(self.fault, text='private transport detail')
            body = json.loads(request.content)
            raw = await self.control.achat(SimpleNamespace(messages=body['messages']))
            return httpx.Response(200, content=json.dumps(raw).encode()+b'\n')

        self.redis = RedisControls(fakeredis.FakeAsyncRedis())
        app = self.app = create_app(
            self.settings, controls_factory=lambda _: self.redis, search_factory=PublicRetrieval,
            client_factory=lambda _: httpx.AsyncClient(base_url='http://ollama', transport=httpx.MockTransport(provider)))
        override_model(app, lambda p: OllamaModel(p, self.settings.options, {'provider': 'ollama', 'fixture': True}))
        app.dependency_overrides[get_controls] = lambda: self.redis
        await self.enterAsyncContext(app.router.lifespan_context(app))
        self.client = await self.enterAsyncContext(httpx.AsyncClient(
            base_url='http://test', transport=httpx.ASGITransport(app),
            headers={'X-API-Key': KEY_A, 'X-Trace-ID': 'a'*32}))

    async def ask(self, question, route='/v1/ask'):
        return await self.client.post(route, json={'question': question, 'mode': 'public_lookup'})

    async def metrics(self):
        response = await self.client.get('/metrics', headers={'X-API-Key': KEY_B})
        self.assertEqual(200, response.status_code)
        self.assertIn('no-store', response.headers['cache-control'])
        return response.json()

    async def test_outage_delivery_stream_and_accepted_job(self):
        self.assertEqual(401, (await self.client.get('/metrics', headers={'X-API-Key': ''})).status_code)
        self.assertEqual(403, (await self.client.get('/metrics')).status_code)
        invalid = await self.client.post('/v1/ask', json={
            'mode': 'public_lookup', 'question': 'First scene briefing', 'fault': 'timeout'})
        self.assertEqual((422, 'invalid_request'), (invalid.status_code, invalid.json()['error']))
        blocked = await self.ask(CASES['irrelevant_action'])
        self.assertEqual(403, blocked.status_code)
        self.assertEqual(0, self.requests)
        self.assertFalse(self.obs.inbox.exists())

        self.fault = 503
        failed = await self.ask('First scene briefing')
        self.assertEqual((503, 'provider_5xx'), (failed.status_code, failed.json()['error']))
        self.assertTrue(1 <= int(failed.headers['Retry-After']) <= 60)
        self.assertNotIn('answer', failed.json())
        first = failed.json()['trace_id']
        self.assertEqual(first, failed.headers['X-Trace-ID'])
        self.assertNotEqual('a'*32, first)
        self.fault = 'timeout'
        streamed = await self.ask('Second scene briefing', '/v1/ask/stream')
        self.assertEqual(200, streamed.status_code)
        self.assertEqual(1, streamed.text.count('event: error'))
        self.assertNotIn('event: result', streamed.text)
        self.assertIn('"error":"provider_timeout"', streamed.text)
        self.assertFalse(self.obs.inbox.exists())

        self.fault = 502
        accepted = await self.client.post('/jobs', json=BRIEF)
        self.assertEqual(202, accepted.status_code)
        job = accepted.json()
        async with asyncio.timeout(8):
            while True:
                poll = await self.client.get(job['status_url'])
                if poll.json()['status'] not in ('running', 'queued'):
                    break
                await asyncio.sleep(.01)
        self.assertEqual(('failed', 'provider_5xx', job['trace_id']),
                         tuple(poll.json()[k] for k in ('status', 'reason', 'trace_id')))
        self.assertNotEqual(job['trace_id'], poll.headers['X-Trace-ID'])
        self.assertNotIn('result', poll.json())
        stages = {s['stage'] for s in self.obs.trace(job['trace_id'])}
        self.assertTrue({'gateway', 'job', 'model', 'input_guardrail', 'queue', 'fallback'} <= stages)
        firing, = [json.loads(s) for s in self.obs.inbox.read_text().splitlines()]
        self.assertEqual([first, streamed.headers['X-Trace-ID'], job['trace_id']], firing['trace_ids'])
        duplicate = await self.ask('Fourth briefing')
        self.assertEqual(503, duplicate.status_code)
        self.assertEqual(1, len(self.obs.inbox.read_text().splitlines()))
        self.assertEqual(4, self.requests)
        self.assertFalse(await self.redis.client.keys('*:public:*'))
        self.fault = None
        self.offset += 61
        self.client.headers['X-Demo-Fault'] = '503'
        control = await self.ask('Prepare a public scene briefing', '/v1/ask/stream')
        self.assertIn('event: result', control.text)
        self.assertIn('"status":"answer"', control.text)
        events = [json.loads(line) for line in self.obs.inbox.read_text().splitlines()]
        self.assertEqual(['firing', 'recovered'], [e['event'] for e in events])
        control_trace = self.obs.trace(control.headers['X-Trace-ID'])
        self.assertTrue({'gateway', 'model', 'tool', 'search', 'first_event', 'first_model_content_token',
                         'first_answer_text', 'output_guardrail'} <= {s['stage'] for s in control_trace})
        self.assertNotIn('fallback', [s['stage'] for s in control_trace])
        stats = await self.metrics()
        self.assertEqual(4, stats['usage']['input_tokens_unknown_calls'])
        self.assertEqual(15*(self.requests-4), stats['usage']['input_tokens_measured'])
        self.assertEqual(6*(self.requests-4), stats['usage']['output_tokens_measured'])
        self.assertEqual({'provider_5xx': 1}, stats['traffic']['jobs'])
        self.assertEqual(1, stats['traffic']['requests']['stream']['provider_timeout'])
        self.assertEqual(3, stats['errors']['provider_5xx'])
        self.assertEqual(1, stats['errors']['guardrail_blocks'])
        self.assertEqual(1, stats['latency']['queue']['job_worker']['samples'])
        self.assertEqual(1, stats['latency']['first_model_content_token']['stream']['samples'])
        self.assertEqual(0, stats['saturation']['queue_depth'])
        self.assertGreater(stats['saturation']['day_tokens_used_or_held'], 0)
        self.assertEqual(1, stats['no_evidence']['denominator'])
        self.assertFalse(stats['alert']['firing'])
        export = json.dumps([stats, events, control_trace])
        for private in (self.control.answer, KEY_A, KEY_B, job['job_id'], 'private transport detail', 'synthetic-demo'):
            self.assertNotIn(private, export)
        self.evidence = {'source': 'offline_asgi_native_transport_control', 'trace': control_trace,
                         'alert_deliveries': events, 'metrics': stats,
                         'wire': {'json': failed.json(), 'retry_after_seconds': int(failed.headers['Retry-After']),
                                  'stream_headers_status': streamed.status_code,
                                  'stream_terminal': next(json.loads(frame.split('data: ', 1)[1])
                                                          for frame in streamed.text.split('\n\n')
                                                          if frame.startswith('event: error\n')),
                                  'accepted_job_terminal': {'status': poll.json()['status'],
                                                            'reason': poll.json()['reason'], 'trace_id': job['trace_id']},
                                  'request_fault_field_status': invalid.status_code,
                                  'healthy_with_fault_header': control.status_code},
                         'failed_job_trace': self.obs.trace(job['trace_id']),
                         'failed_stream_trace': self.obs.trace(streamed.headers['X-Trace-ID'])}

    async def test_no_evidence_requires_a_measured_empty_search(self):
        self.app.state.sessions.search.native.hits = []
        original = self.control.achat

        async def stop_when_empty(call):
            result = await original(call)
            if any(m['role'] == 'tool' for m in call.messages):
                result['message']['content'] = json.dumps({'status': 'abstain', 'answer': 'Insufficient evidence.',
                                                           'citations': []})
            return result

        with patch.object(self.control, 'achat', stop_when_empty):
            reply = await self.ask('Prepare an adventure briefing')
        self.assertEqual('abstain', reply.json()['status'])
        stats = await self.metrics()
        self.assertEqual({'numerator': 1, 'denominator': 1, 'fraction': 1}, stats['no_evidence'])
        self.assertTrue(all(n == 0 for n in stats['errors'].values()))
        self.assertFalse(self.obs.inbox.exists())

    async def test_upstream_and_gateway_429_have_different_counters(self):
        self.app.state.settings = replace(self.settings, request_limit=1)
        self.fault = 429
        upstream = await self.ask('First call')
        limited = await self.ask('Second call')
        self.assertEqual((429, 'provider_429'), (upstream.status_code, upstream.json()['error']))
        self.assertEqual((429, 'rate_limited'), (limited.status_code, limited.json()['error']))
        stats = await self.metrics()
        self.assertEqual(1, stats['errors']['provider_429'])
        self.assertEqual(1, stats['errors']['gateway_429'])
        self.assertEqual(2, stats['saturation']['rate_window_attempts'])
        self.assertEqual(1, self.requests)
        self.assertFalse(self.obs.inbox.exists())

    async def test_active_work_and_unavailable_redis_are_visible_to_operator(self):
        self.control.release.clear()
        work = asyncio.create_task(self.ask('Prepare a public scene briefing'))
        try:
            await asyncio.wait_for(self.control.started.wait(), 3)
            busy = (await self.metrics())['saturation']
            self.assertEqual(1, busy['model_attempts_active'])
            self.assertEqual(1, busy['agent_turns_active'])
            self.assertGreater(busy['day_tokens_used_or_held'], 100)
            self.assertEqual(self.settings.session_capacity, busy['model_attempt_capacity'])
        finally:
            self.control.release.set()
            await work
        with patch.object(self.redis, '_execute', side_effect=ControlsUnavailable):
            unknown = (await self.metrics())['saturation']
        self.assertEqual(0, unknown['model_attempts_active'])
        self.assertIsNone(unknown['rate_window_attempts'])
        self.assertIsNone(unknown['day_tokens_used_or_held'])
        self.assertIsNone(unknown['queue_depth'])

    async def test_job_missing_required_second_source_counts_once(self):
        self.control.citations = ('E1',)
        accepted = await self.client.post('/jobs', json=BRIEF)
        job = accepted.json()
        async with asyncio.timeout(8):
            while True:
                status = (await self.client.get(job['status_url'])).json()
                if status['status'] not in ('running', 'queued'):
                    break
                await asyncio.sleep(.01)
        self.assertEqual(('failed', 'insufficient_evidence'), (status['status'], status['reason']))
        self.assertNotIn('result', status)
        stats = await self.metrics()
        self.assertEqual({'numerator': 1, 'denominator': 1, 'fraction': 1}, stats['no_evidence'])
        self.assertEqual(0, stats['errors']['provider_5xx'])

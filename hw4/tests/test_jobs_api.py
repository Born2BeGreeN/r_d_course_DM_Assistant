"""Offline HTTP job lifecycle with the real planner, evidence checks and Redis scripts."""
import asyncio
from contextlib import asynccontextmanager
from dataclasses import replace
import json
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch
from uuid import uuid4

import fakeredis
import httpx

from hw3.search_worker import project
from hw4.api import Settings, create_app
from hw4.gateway import get_controls
from hw4.http_contracts import Grant
from hw4.job_store import RedisJobStore
from hw4.public_output import public_chunk_reference, public_corpus
from hw4.redis_controls import RedisControls
from hw4.tests.model_override import override_model


SOURCES = ['dm_redwater_nell_vey', 'dm_witchlight_borrowed_echo_booth']
BRIEF = {'brief': {'source_ids': SOURCES}}
KEY_A, KEY_B = 'offline-synthetic-key-a', 'offline-synthetic-key-b'


class PublicRetrieval:
    def __init__(self):
        chunks = public_corpus()[1].values()
        self.hits = [next(row for row in chunks if row['document_id'] == doc
                          and public_chunk_reference(row)) for doc in SOURCES]

    def search_adventure(self, arguments):
        selected = arguments['filters']['document_id']
        return project({'index_id': 'a' * 64, 'results': [row for row in self.hits if row['document_id'] == selected]})

    def close(self):
        pass


class ControlledModel:
    identity = 'offline-job-model'

    def __init__(self, *, hold=False, citations=('E1', 'E2'), answer='Nell and the Borrowed Echo Booth.'):
        self.calls = []
        self.started = asyncio.Event()
        self.release = asyncio.Event()
        self.cancelled = False
        self.answer = answer
        self.citations = citations
        if not hold:
            self.release.set()

    async def achat(self, call):
        self.calls.append(call)
        self.started.set()
        try:
            await self.release.wait()
        except asyncio.CancelledError:
            self.cancelled = True
            raise
        if any(m['role'] == 'tool' for m in call.messages):
            content = json.dumps({'status': 'answer', 'answer': self.answer, 'citations': self.citations})
            message = {'role': 'assistant', 'content': content}
        else:
            actions = [{'function': {'name': 'search_adventure',
                                     'arguments': {'query': doc, 'filters': {'document_id': doc}}}}
                       for doc in SOURCES]
            message = {'role': 'assistant', 'content': '', 'tool_calls': actions}
        return {'message': message, 'done': True, 'done_reason': 'stop', 'prompt_eval_count': 15, 'eval_count': 6}


class JobApiTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.temp = TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.server = fakeredis.FakeServer()

    def fresh_controls(self):
        return RedisControls(fakeredis.FakeAsyncRedis(server=self.server))

    @asynccontextmanager
    async def application(self, model, *, principal='demo', **limits):
        # Same campaign-capable principal for both credentials isolates key ownership.
        grant = Grant(principal, ('A',), can_confirm=True)
        settings = Settings(api_keys={KEY_A: grant, KEY_B: grant}, state_dir=Path(self.temp.name),
                            request_limit=5000, **limits)
        controls = self.fresh_controls()
        app = create_app(settings, controls_factory=lambda _: controls, search_factory=PublicRetrieval)
        override_model(app, lambda _: model)
        app.dependency_overrides[get_controls] = lambda: controls
        async with app.router.lifespan_context(app):
            async with httpx.AsyncClient(transport=httpx.ASGITransport(app), base_url='http://test',
                                         headers={'X-API-Key': KEY_A}) as client:
                yield app, client

    async def submit(self, client):
        response = await client.post('/jobs', json=BRIEF)
        self.assertEqual(202, response.status_code, response.text)
        item = response.json()
        self.assertEqual('/jobs/' + item['job_id'], item['status_url'])
        self.assertEqual(item['status_url'], response.headers['Location'])
        return item

    async def status(self, client, job):
        response = await client.get(job['status_url'])
        self.assertEqual(200, response.status_code, response.text)
        item = response.json()
        self.assertEqual(job['job_id'], item['job_id'])
        self.assertEqual(job['trace_id'], item['trace_id'])
        return item

    async def terminal(self, client, job):
        async with asyncio.timeout(8):
            while True:
                item = await self.status(client, job)
                if item['status'] not in ('queued', 'running'):
                    return item
                await asyncio.sleep(.03)

    async def test_result_uses_public_agent_evidence_linked_trace_and_token_ledger(self):
        model = ControlledModel()
        with (patch('hw3.notes_client.NotesClient.connect', side_effect=AssertionError('private discovery')),
              patch('hw3.overlay_rag.OverlayIndex.__init__', side_effect=AssertionError('private catalog')),
              patch('hw4.service.NoteStore', side_effect=AssertionError('notebook opened'))):
            async with self.application(model) as (app, client):
                with self.assertLogs(level='INFO') as logs:
                    job = await self.submit(client)
                    status = await self.terminal(client, job)
                self.assertEqual('succeeded', status['status'], status)
                result = status['result']
                self.assertEqual({'answer', 'status', 'sources', 'response_id', 'trace_id'}, set(result))
                self.assertEqual(job['trace_id'], result['trace_id'])
                self.assertEqual('answer', result['status'])
                self.assertEqual(model.answer, result['answer'])
                self.assertEqual(set(SOURCES), {r['document_id'] for r in result['sources']})
                for source in result['sources']:
                    self.assertEqual({'document_id', 'version', 'pages', 'section', 'anchor'}, set(source))
                    self.assertTrue(source['pages'] or source['section'] or source['anchor'])
                self.assertEqual(['search_adventure'], [t['function']['name'] for t in model.calls[0].tools])
                self.assertEqual({}, app.state.sessions.entries)
                ledger, = await app.state.controls.client.keys('*:tokens:*')
                self.assertEqual(21 * len(model.calls), int(await app.state.controls.client.hget(ledger, 'used')))
                for private in (model.answer, KEY_A):
                    self.assertNotIn(private, '\n'.join(logs.output))
                # A stored result from a damaged record must pass the public checks again on GET.
                result['sources'][0]['anchor'] = 'offline-unpublished-section'
                await app.state.controls.client.hset(app.state.jobs.store.records + job['job_id'],
                                                     'result', json.dumps(result))
                rejected = await client.get(job['status_url'])
                self.assertEqual(502, rejected.status_code)
                self.assertNotIn('offline-unpublished-section', rejected.text)

    async def test_foreign_job_is_indistinguishable_from_missing_for_other_key(self):
        model = ControlledModel(hold=True)
        async with self.application(model) as (_, client):
            job = await self.submit(client)
            await asyncio.wait_for(model.started.wait(), 6)
            self.assertEqual('running', (await self.status(client, job))['status'])
            denied_bodies = []
            for path in (job['status_url'], '/jobs/' + uuid4().hex):
                denied = await client.get(path, headers={'X-API-Key': KEY_B})
                self.assertEqual(404, denied.status_code)
                message = denied.json()
                self.assertNotIn(job['trace_id'], denied.text)
                message.pop('trace_id', None)
                denied_bodies.append(message)
            self.assertEqual(denied_bodies[0], denied_bodies[1])
            for method, path in (('GET', job['status_url']), ('POST', '/jobs')):
                unauthorized = await client.request(method, path, headers={'X-API-Key': ''}, content=b'{')
                self.assertEqual(401, unauthorized.status_code)

    async def test_rejects_private_action_and_spoofed_scope_before_enqueue(self):
        model = ControlledModel()
        async with self.application(model) as (app, client):
            for body in ({'brief': 'Save a private notebook entry offline-private-marker'},
                         {**BRIEF, 'owner': 'offline-private-marker'}, {**BRIEF, 'campaign': 'A'},
                         {'brief': {'source_ids': [SOURCES[0], 'offline-private-marker']}},
                         {'brief': {'source_ids': SOURCES, 'question': 'offline-private-marker'}},
                         {'brief': {'source_ids': [SOURCES[0]] * 2}}):
                response = await client.post('/jobs', json=body)
                self.assertEqual(422, response.status_code, response.text)
                self.assertNotIn('offline-private-marker', response.text)
            self.assertFalse(model.calls)
            self.assertFalse(await app.state.controls.client.keys('*:tokens:*'))

    async def test_unavailable_redis_never_returns_accepted_or_invokes_model(self):
        model = ControlledModel()
        async with self.application(model) as (app, client):
            controls = app.state.controls
            self.server.connected = False
            try:
                response = await client.post('/jobs', json=BRIEF)
                self.assertEqual(503, response.status_code)
            finally:
                self.server.connected = True
            admit = controls.rate_limit

            async def lose_connection_after_admission(*args):
                await admit(*args)
                self.server.connected = False

            with patch.object(controls, 'rate_limit', lose_connection_after_admission):
                try:
                    response = await client.post('/jobs', json=BRIEF)
                    self.assertEqual(503, response.status_code)
                finally:
                    self.server.connected = True
            self.assertFalse(await controls.client.keys('*:jobs:record:*'))
            self.assertFalse(model.calls)

    async def test_claim_reply_after_deadline_spends_no_model_tokens(self):
        original_claim = RedisJobStore.claim

        async def delayed_reply(store):
            job = await original_claim(store)
            if job is not None:
                # Redis computed time remaining before its reply was delayed.
                await asyncio.sleep(.03)
                return replace(job, remaining_seconds=.01)
            return None

        model = ControlledModel()
        with patch.object(RedisJobStore, 'claim', delayed_reply):
            async with self.application(model) as (app, client):
                status = await self.terminal(client, await self.submit(client))
                self.assertEqual(('failed', 'runtime_deadline'), (status['status'], status['reason']))
                self.assertFalse(model.calls)
                self.assertFalse(await app.state.controls.client.keys('*:tokens:*'))

    async def test_budget_and_output_failures_publish_no_partial_result(self):
        cases = [(ControlledModel(), 1), (ControlledModel(citations=('E1',)), 100_000),
                 (ControlledModel(answer='<think>offline-private-marker</think>'), 100_000)]
        for model, allowance in cases:
            with self.subTest(allowance=allowance, citations=model.citations):
                async with self.application(model, daily_tokens=allowance) as (_, client):
                    with self.assertLogs(level='INFO') as logs:
                        status = await self.terminal(client, await self.submit(client))
                    self.assertEqual('failed', status['status'], status)
                    self.assertTrue(status['reason'])
                    self.assertIsNone(status.get('result'))
                    self.assertNotIn('offline-private-marker', json.dumps(status))
                    self.assertNotIn('offline-private-marker', '\n'.join(logs.output))
                    if allowance == 1:
                        self.assertFalse(model.calls)
                        self.assertEqual('daily_token_limit', status['reason'])
                    else:
                        self.assertTrue(model.calls)

    async def test_restart_preserves_queue_interrupts_running_and_does_not_replay_model(self):
        first_model = ControlledModel(hold=True)
        async with self.application(first_model, job_queue_capacity=1) as (_, client):
            running = await self.submit(client)
            await asyncio.wait_for(first_model.started.wait(), 6)
            queued = await self.submit(client)
            self.assertEqual('running', (await self.status(client, running))['status'])
            self.assertEqual('queued', (await self.status(client, queued))['status'])
            full = await client.post('/jobs', json=BRIEF)
            self.assertEqual(503, full.status_code, full.text)
            self.assertEqual(1, len(first_model.calls))
        self.assertTrue(first_model.cancelled)
        second_model = ControlledModel(hold=True)
        async with self.application(second_model, job_queue_capacity=1) as (_, client):
            abandoned = await self.terminal(client, running)
            self.assertEqual('interrupted', abandoned['status'], abandoned)
            self.assertEqual('worker_interrupted', abandoned['reason'])
            self.assertIsNone(abandoned.get('result'))
            await asyncio.wait_for(second_model.started.wait(), 6)
            self.assertEqual('running', (await self.status(client, queued))['status'])
            second_model.release.set()
            completed = await self.terminal(client, queued)
            self.assertEqual('succeeded', completed['status'])
            self.assertEqual(queued['trace_id'], completed['result']['trace_id'])
            self.assertEqual(set(SOURCES), {source['document_id'] for source in completed['result']['sources']})
            self.assertEqual(abandoned, await self.status(client, running))
            self.assertEqual(2, len(second_model.calls))
            self.assertEqual(1, sum(not any(m['role'] == 'tool' for m in call.messages)
                                    for call in second_model.calls))

    async def test_reassigned_key_cannot_read_or_execute_queued_job_on_restart(self):
        first_model = ControlledModel(hold=True)
        async with self.application(first_model) as (_, client):
            await self.submit(client)
            await asyncio.wait_for(first_model.started.wait(), 6)
            queued = await self.submit(client)
            self.assertEqual('queued', (await self.status(client, queued))['status'])
        replacement = ControlledModel()
        async with self.application(replacement, principal='replacement') as (app, client):
            denied = await client.get(queued['status_url'])
            self.assertEqual(404, denied.status_code)
            record = app.state.jobs.store.records + queued['job_id']
            async with asyncio.timeout(6):
                while await app.state.controls.client.hget(record, 'status') != b'failed':
                    await asyncio.sleep(.03)
            self.assertFalse(replacement.calls)
        async with self.application(replacement) as (_, client):
            status = await self.status(client, queued)
            self.assertEqual(('failed', 'owner_unavailable'), (status['status'], status['reason']))
            self.assertIsNone(status.get('result'))
            self.assertFalse(replacement.calls)

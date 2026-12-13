"""Gateway-level ordering and isolation with the real planner and a virtual Redis clock."""
import asyncio
from dataclasses import replace
import json
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import httpx

from hw4.api import Settings, create_app
from hw4.answer_cache import file_hash
from hw4.http_contracts import Grant
from hw4.tests.fake_redis import use_fake_controls
from hw4.tests.model_override import override_model
from hw4.tests.test_public_policy import Native, Script


KEY_A, KEY_B = 'test-A-' * 4, 'test-B-' * 4
ASK = {'mode': 'public_lookup', 'question': 'Where does Nell work?'}


class MeteredScript(Script):
    identity = {'tag': 'controlled', 'digest': 'f' * 64}

    async def achat(self, call):
        raw = await super().achat(call)
        return {**raw, 'done': True, 'done_reason': 'stop', 'prompt_eval_count': 15, 'eval_count': 6}


class GatewayControlsTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        self.now = 123.4
        self.config = Settings(api_keys={KEY_A: Grant('reader'), KEY_B: Grant('reader')},
                               state_dir=Path(directory), request_limit=2, window_seconds=60, cache_ttl=10)
        self.model = MeteredScript()
        self.app = create_app(self.config, search_factory=Native)
        override_model(self.app, lambda _: self.model)
        self.redis = use_fake_controls(self.app, clock=lambda: self.now)
        await self.enterAsyncContext(self.app.router.lifespan_context(self.app))
        # The controlled retriever supplies this test index independently of installed HW2 assets.
        self.app.state.answer_cache = replace(self.app.state.answer_cache, index_revision='fixture-index')
        self.http = await self.enterAsyncContext(httpx.AsyncClient(
            transport=httpx.ASGITransport(app=self.app), base_url='http://test'))

    async def ask(self, key=KEY_A, *, body=ASK, path='/v1/ask'):
        return await self.http.post(path, json=body, headers={'X-API-Key': key})

    async def test_fixed_window_hit_costs_no_tokens_and_keys_are_independent(self):
        first = await self.ask()
        self.assertEqual('answer', first.json()['status'])
        self.assertEqual(1, len(self.redis.cache))
        calls, usage = len(self.model.calls), sum(self.redis.budgets.values())
        self.assertGreater(calls, 0)
        self.assertEqual(21*calls, usage)
        self.now += 2.1
        hit = await self.ask()
        self.assertEqual(first.json()['answer'], hit.json()['answer'])
        for identifier in ('response_id', 'trace_id'):
            self.assertNotEqual(first.json()[identifier], hit.json()[identifier])
        denied = await self.ask(path='/v1/ask/stream')
        self.assertEqual((429, '55'), (denied.status_code, denied.headers['Retry-After']))
        self.assertEqual('rate_limited', denied.json()['error'])
        separate = await self.ask(KEY_B)
        self.assertEqual(200, separate.status_code)
        self.assertEqual(calls, len(self.model.calls))
        self.assertEqual(usage, sum(self.redis.budgets.values()))
        self.now = 180
        self.assertEqual(200, (await self.ask()).status_code)

    async def test_expiry_policy_revision_and_storage_minimization(self):
        async def answered():
            r = await self.ask(KEY_A if int(self.now) == 123 else KEY_B)
            self.assertEqual('answer', r.json().get('status'), r.text)
        await answered()
        digest, (data, expires) = next(iter(self.redis.cache.items()))
        self.assertEqual(self.now+10, expires)
        self.assertRegex(digest, '^[a-f0-9]{64}$')
        for forbidden in (ASK['question'], KEY_A, KEY_B, 'trace_id', 'response_id', 'seen', 'memory_before'):
            self.assertNotIn(forbidden.encode(), data)
        calls = len(self.model.calls)
        await answered()
        self.assertEqual(calls, len(self.model.calls))
        self.now += 10
        await answered()
        self.assertEqual(2*calls, len(self.model.calls))
        self.app.state.answer_cache = replace(self.app.state.answer_cache, policy_revision='changed-prompt')
        await answered()
        self.assertEqual(3*calls, len(self.model.calls))
        self.assertEqual(2, len(self.redis.cache))

    async def test_auth_outage_and_polling_before_state_or_model(self):
        self.redis.available = False
        denied = await self.ask('invalid')
        self.assertEqual(401, denied.status_code)
        self.assertEqual({}, self.redis.windows)
        for path in ('/v1/ask', '/v1/ask/stream', '/chat'):
            r = await self.ask(path=path)
            self.assertEqual(503, r.status_code)
        self.assertEqual('ok', (await self.http.get('/healthz')).json()['status'])
        self.assertEqual([], self.model.calls)
        self.redis.available = True
        # Authenticated schema errors and authenticated approval polling use the same window.
        bad = await self.http.post('/v1/ask', content=b'{', headers={'X-API-Key': KEY_A, 'Content-Type':'application/json'})
        self.assertEqual(422, bad.status_code)
        polling = await self.http.get('/v1/approvals?campaign=A&session_id=none', headers={'X-API-Key': KEY_A})
        self.assertEqual(403, polling.status_code)
        self.assertEqual(429, (await self.ask()).status_code)
        self.assertEqual([], self.model.calls)

    async def test_editing_a_prompt_in_this_lifespan_forces_new_generation(self):
        prompt = self.config.state_dir / 'test-prompt.txt'
        prompt.write_text('Original prompt.', encoding='utf8')
        self.app.state.answer_cache = replace(self.app.state.answer_cache,
                                               prompt_files=((prompt, file_hash(prompt)),))
        first = await self.ask()
        self.assertEqual('answer', first.json()['status'])
        calls = len(self.model.calls)
        await self.ask()
        self.assertEqual(calls, len(self.model.calls))
        prompt.write_text('Updated prompt.', encoding='utf8')
        fresh = await self.ask(KEY_B)
        self.assertEqual('answer', fresh.json()['status'])
        self.assertEqual(2*calls, len(self.model.calls))

    async def test_budget_hit_and_atomic_last_reservation(self):
        # Two independent credentials map to the same principal.
        bounds = self.config.options.context + 1536
        self.app.state.settings = replace(self.config, daily_tokens=bounds, request_limit=30)
        original = self.model.achat
        entered, release = asyncio.Event(), asyncio.Event()
        async def held(call):
            entered.set()
            await release.wait()
            return {'message': {'role':'assistant','content':json.dumps({
                'answer':'No.', 'status':'abstain','citations':[]})}, 'done_reason':'stop',
                'prompt_eval_count':12,'eval_count':5}
        self.model.achat = held
        held_request = asyncio.create_task(self.ask())
        try:
            await asyncio.wait_for(entered.wait(), 5)
            denied = await self.ask()
            self.assertEqual(429, denied.status_code)
            self.assertEqual(str(86400-int(self.now)), denied.headers['Retry-After'])
            self.assertEqual('daily_token_limit', denied.json()['error'])
            other = asyncio.create_task(self.ask(KEY_B))
            async with asyncio.timeout(5):
                while len(self.redis.holds) != 2:
                    await asyncio.sleep(.001)
        finally:
            release.set()
            await held_request
        self.assertEqual(200, (await other).status_code)
        self.assertEqual([17, 17], sorted(self.redis.budgets.values()))
        self.model.achat = original
        self.app.state.settings = replace(self.config, request_limit=30)
        first = await self.ask()
        self.assertEqual('answer', first.json()['status'])
        calls = len(self.model.calls)
        self.app.state.settings = replace(self.config, daily_tokens=1, request_limit=30)
        self.assertEqual(200, (await self.ask(KEY_B)).status_code)
        self.assertEqual(calls, len(self.model.calls))

    async def test_auth_precedes_reading_body_and_charging_redis(self):
        async def unexpected_read():
            raise AssertionError('unauthenticated request body read')
        events = []
        async def collect(message):
            events.append(message)
        path = '/v1/ask/stream'
        await self.app({'type':'http','asgi':{'version':'3.0','spec_version':'2.4'},
                        'scheme':'http','method':'POST','http_version':'1.1',
                        'path':path,'raw_path':path.encode(),'query_string':b'',
                        'headers':[(b'content-type', b'application/json')],
                        'client':('127.0.0.1',1),'server':('test',80)}, unexpected_read, collect)
        self.assertEqual(401, events[0]['status'])
        self.assertFalse(self.redis.windows)

    async def test_open_stream_reports_daily_retry_without_model_or_cache_insert(self):
        self.app.state.settings = replace(self.config, daily_tokens=1)
        response = await self.ask(path='/v1/ask/stream')
        self.assertEqual(200, response.status_code)
        frames = response.text.strip().split('\n\n')
        self.assertEqual(['event: progress', 'event: error'], [f.splitlines()[0] for f in frames])
        failure = json.loads(frames[-1].split('data: ')[1])
        self.assertEqual(('daily_token_limit', 429, 86400-int(self.now)),
                         (failure['error'], failure['http_status'], failure['retry_after_seconds']))
        self.assertFalse(self.redis.cache)
        self.assertEqual([], self.model.calls)

    async def test_partial_stream_cannot_seed_cache(self):
        path = '/v1/ask/stream'
        request = asyncio.Queue()
        request.put_nowait({'type':'http.request','body':json.dumps(ASK).encode(),'more_body':False})
        async def send(message):
            if b'event: result' in message.get('body', b''):
                raise OSError('simulated closed transport before terminal delivery')
        await self.app({'type':'http','asgi':{'version':'3.0','spec_version':'2.4'},
                        'scheme':'http','method':'POST','http_version':'1.1',
                        'path':path,'raw_path':path.encode(),'query_string':b'',
                        'headers':[(b'content-type', b'application/json'),(b'x-api-key',KEY_A.encode())],
                        'client':('127.0.0.1',1),'server':('test',80)}, request.get, send)
        self.assertGreater(len(self.model.calls), 0)
        self.assertFalse(self.redis.cache)
        full = await self.ask(path=path)
        self.assertEqual(1, full.text.count('event: result'))
        self.assertEqual(1, len(self.redis.cache))
        calls = len(self.model.calls)
        hit = await self.ask(KEY_B, path=path)
        self.assertEqual(1, hit.text.count('event: result'))
        self.assertNotIn('model_started', hit.text)
        self.assertEqual(calls, len(self.model.calls))

    async def test_private_and_personalized_paths_never_read_or_write_shared_answers(self):
        self.app.state.settings = replace(self.config, request_limit=30,
                                          api_keys={KEY_A: Grant('reader', ('A',)), KEY_B: Grant('reader')})
        self.assertEqual('answer', (await self.ask()).json()['status'])
        self.assertEqual(1, len(self.redis.cache))
        with (patch.object(self.redis, 'cache_get') as read,
              patch.object(self.redis, 'cache_set') as write):
            for body in ({**ASK, 'mode':'campaign', 'session_id':'private-session', 'campaign':'A'},
                         {**ASK, 'question':'Where did we stop?'},
                         {**ASK, 'question':'Who is Nell Vey? Contact me at demo@example.test'}):
                calls = len(self.model.calls)
                self.assertEqual(200, (await self.ask(body=body)).status_code)
                self.assertGreater(len(self.model.calls), calls)
            calls = len(self.model.calls)
            denied = await self.ask(body={**ASK, 'question':'Save my notebook entry about Nell.'})
            self.assertEqual((403, 'scope_denied'), (denied.status_code, denied.json()['error']))
            self.assertEqual(calls, len(self.model.calls))
            read.assert_not_awaited()
            write.assert_not_awaited()


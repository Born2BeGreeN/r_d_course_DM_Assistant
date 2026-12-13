"""Offline concurrency/contract tests; no live model or paid inference."""
import asyncio
from copy import deepcopy
import json
from pathlib import Path
import tempfile
import threading
import time
import unittest
from unittest.mock import patch

import httpx

from hw3.model_call import ModelCall, call_model
from hw3.runtime_agent import AgentRuntime
from hw4.api import Settings, authenticate, create_app
from hw4.gateway import Credential
from hw4.tests.fake_redis import use_fake_controls
from hw4.tests.model_override import override_model
from hw4.provider import (AsyncOllama, OllamaOptions, ProviderRateLimit,
                          ModelCallDeadline, ProviderPoolTimeout, ProviderServerError, ProviderTimeout)
from hw4.service import HttpRuntime, Principal, SearchOwner


def final():
    return {'message': {'role': 'assistant', 'content': json.dumps({
        'status': 'abstain', 'answer': 'Synthetic controlled answer', 'citations': []})},
        'done': True, 'done_reason': 'stop', 'prompt_eval_count': 17, 'eval_count': 9}


class EmptyNative:
    def __init__(self):
        self.closed = 0
        self.timeout = 0

    def search_adventure(self, arguments):
        return {'contract_version': '1.0.0', 'status': 'ok', 'index_id': 'a'*64, 'results': []}

    def close(self):
        self.closed += 1

    def abort(self):
        raise AssertionError('A request must not abort the shared owner')


class ControlledModel:
    identity = {'tag': 'offline-controlled', 'digest': 'a'*64}

    def __init__(self):
        self.calls = []
        self.release = asyncio.Event()
        self.overlap = asyncio.Event()
        self.entered = asyncio.Event()
        self.active = 0
        self.maximum = 0
        self.cancelled = 0

    def chat(self, *args):
        raise AssertionError('Sync model adapter reached by HTTP')

    async def achat(self, call):
        self.calls.append(deepcopy(call))
        self.active += 1
        self.maximum = max(self.maximum, self.active)
        self.entered.set()
        if self.active >= 2:
            self.overlap.set()
        try:
            await self.release.wait()
            return final()
        except asyncio.CancelledError:
            self.cancelled += 1
            raise
        finally:
            self.active -= 1


class CountingClient(httpx.AsyncClient):
    closes = 0

    async def aclose(self):
        self.closes += 1
        await super().aclose()


class ProviderTests(unittest.IsolatedAsyncioTestCase):
    async def test_native_payload_options_usage_finish_and_parallel_schemas(self):
        bodies = []
        both = asyncio.Event()
        async def handler(request):
            body = json.loads(request.content)
            bodies.append(body)
            if len(bodies) == 2:
                both.set()
            await both.wait()
            return httpx.Response(200, json={'message': {'role': 'assistant', 'content': '',
                'tool_calls': [{'id': 'native-id', 'function': {'name': 'search_adventure', 'arguments': {'query': 'x'}}}]},
                'done_reason': 'length', 'prompt_eval_count': 23, 'eval_count': 7, 'total_duration': 12345})
        async with httpx.AsyncClient(base_url='http://ollama:11434', transport=httpx.MockTransport(handler)) as client:
            provider = AsyncOllama(client)
            messages = [{'role': 'system', 'content': 'one'}, {'role': 'system', 'content': 'two'},
                        {'role': 'tool', 'tool_call_id': 'previous', 'content': 'evidence'}]
            first = ModelCall(messages, [], 10, 4096, 2, {'type': 'object'})
            second = ModelCall(messages, [], 20, 8192, 2)
            results = await asyncio.wait_for(asyncio.gather(
                provider.chat(first, OllamaOptions(context=4096)),
                provider.chat(second, OllamaOptions(context=8192))), 3)
        self.assertEqual([4096, 8192], [b['options']['num_ctx'] for b in bodies])
        self.assertIn('format', bodies[0])
        self.assertNotIn('format', bodies[1])
        self.assertEqual('previous', bodies[0]['messages'][-1]['tool_call_id'])
        self.assertEqual(3, len(messages))  # Input list untouched.
        self.assertEqual('length', results[0]['done_reason'])
        self.assertEqual(23, results[0]['prompt_eval_count'])
        self.assertEqual('native-id', results[0]['message']['tool_calls'][0]['id'])
        self.assertGreaterEqual(results[0]['_transport']['elapsed_s'], 0)

    async def test_typed_errors_no_body_or_url_in_error(self):
        for status, error_type in [(429, ProviderRateLimit), (503, ProviderServerError)]:
            async def handler(request):
                return httpx.Response(status, headers={'retry-after': '7'}, text='PRIVATE_SECRET')
            async with httpx.AsyncClient(base_url='http://ollama:11434', transport=httpx.MockTransport(handler)) as client:
                with self.assertRaises(error_type) as caught:
                    await AsyncOllama(client).request('POST', '/api/chat', {}, 1)
                self.assertEqual(status, caught.exception.signal['status'])
                self.assertNotIn('PRIVATE_SECRET', str(caught.exception))
                self.assertIsNone(caught.exception.signal['input_tokens'])
        async def slow(request):
            await asyncio.Event().wait()
        async with httpx.AsyncClient(base_url='http://ollama:11434', transport=httpx.MockTransport(slow)) as client:
            with self.assertRaises(ModelCallDeadline):
                await AsyncOllama(client).request('POST', '/api/chat', {}, .02)
        for fault, error_type in [(httpx.PoolTimeout('pool'), ProviderPoolTimeout),
                                  (httpx.ReadTimeout('upstream'), ProviderTimeout)]:
            async def timeout(request):
                raise fault
            async with httpx.AsyncClient(base_url='http://ollama', transport=httpx.MockTransport(timeout)) as client:
                with self.assertRaises(error_type) as caught:
                    await AsyncOllama(client).request('POST', '/api/chat', {}, 1)
                self.assertIsNone(caught.exception.signal['status'])


class ApiTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.model = ControlledModel()
        self.native = EmptyNative()
        self.client = CountingClient(base_url='http://ollama:11434', transport=httpx.MockTransport(
            lambda request: httpx.Response(200, json=final())))
        self.config = Settings(api_keys={'a'*24: Principal('alice', 'A'), 'b'*24: Principal('bob', 'B')},
                               state_dir=Path(self.directory.name))
        self.app = create_app(self.config, client_factory=lambda _: self.client, search_factory=lambda: self.native)
        override_model(self.app, lambda _: self.model)
        use_fake_controls(self.app)
        self.lifespan = self.app.router.lifespan_context(self.app)
        await self.lifespan.__aenter__()
        self.http = httpx.AsyncClient(transport=httpx.ASGITransport(app=self.app), base_url='http://test')

    async def asyncTearDown(self):
        self.model.release.set()
        await self.http.aclose()
        await self.lifespan.__aexit__(None, None, None)
        self.assertEqual(1, self.client.closes)
        self.assertTrue(self.client.is_closed)
        self.assertEqual(1, self.native.closed)
        self.directory.cleanup()

    async def post(self, question, session='same', key='a'*24, **extra):
        return await self.http.post('/chat', headers={'x-api-key': key},
                                    json={'question': question, 'session_id': session, **extra})

    async def test_independent_http_requests_overlap_responsive_and_scope_isolated(self):
        a = asyncio.create_task(self.post('ALICE_ONLY'))
        b = asyncio.create_task(self.post('BOB_ONLY', key='b'*24))
        try:
            await asyncio.wait_for(self.model.overlap.wait(), 15)
            ticks = 0
            for _ in range(10):
                await asyncio.sleep(.001)
                ticks += 1
            self.assertEqual(10, ticks)
            self.assertFalse(a.done())
            self.assertFalse(b.done())
            self.assertEqual(2, self.model.maximum)
            self.model.release.set()
            results = await asyncio.gather(a,b)
            self.assertEqual([200,200], [r.status_code for r in results])
            await self.post('ALICE_FOLLOWUP')
            await self.post('BOB_FOLLOWUP', key='b'*24)
            alice = json.dumps(self.model.calls[-2].messages)
            bob = json.dumps(self.model.calls[-1].messages)
            self.assertIn('ALICE_ONLY', alice)
            self.assertNotIn('BOB_ONLY', alice)
            self.assertIn('BOB_ONLY', bob)
            self.assertNotIn('ALICE_ONLY', bob)
            entries = list(self.app.state.sessions.entries.values())
            self.assertIsNot(entries[0].runtime.ledger, entries[1].runtime.ledger)
            self.assertIsNot(entries[0].runtime.gate, entries[1].runtime.gate)
            self.assertNotEqual(entries[0].runtime.trusted.database, entries[1].runtime.trusted.database)
            self.assertIs(HttpRuntime.answer, AgentRuntime.answer)
        finally:
            self.model.release.set()
            await asyncio.gather(a,b,return_exceptions=True)

    async def test_same_session_serializes_and_cancel_releases_lock(self):
        a = asyncio.create_task(self.post('first'))
        await asyncio.wait_for(self.model.entered.wait(), 15)
        b = asyncio.create_task(self.post('second'))
        await asyncio.sleep(.05)
        self.assertEqual(1, len(self.model.calls))
        a.cancel()
        with self.assertRaises(asyncio.CancelledError):
            await a
        self.model.release.set()
        response = await asyncio.wait_for(b, 15)
        self.assertEqual(200, response.status_code)
        self.assertEqual(1, self.model.maximum)
        self.assertEqual(1, self.model.cancelled)

    async def test_same_principal_different_session_overlaps(self):
        a = asyncio.create_task(self.post('ONE', session='one'))
        b = asyncio.create_task(self.post('TWO', session='two'))
        try:
            await asyncio.wait_for(self.model.overlap.wait(), 15)
        finally:
            self.model.release.set()
            await asyncio.gather(a,b)

    async def test_same_principal_and_session_different_trusted_campaign(self):
        self.model.release.set()
        await self.post('CAMPAIGN_A_PRIVATE')
        self.app.dependency_overrides[authenticate] = lambda: Credential(Principal('alice', 'B'), 'test-alice')
        result = await self.post('CAMPAIGN_B_QUERY')
        self.assertEqual(200, result.status_code)
        self.assertNotIn('CAMPAIGN_A_PRIVATE', json.dumps(self.model.calls[-1].messages))
        self.assertEqual(2, len(self.app.state.sessions.entries))
        self.app.dependency_overrides.clear()

    async def test_blocking_sqlite_hook_is_off_loop(self):
        entered, release = threading.Event(), threading.Event()
        original = AgentRuntime.notebook_ids
        def slow(runtime):
            entered.set()
            release.wait(5)
            return original(runtime)
        self.model.release.set()
        with patch.object(AgentRuntime, 'notebook_ids', slow):
            request = asyncio.create_task(self.post('read'))
            try:
                async with asyncio.timeout(3):
                    while not entered.is_set():
                        await asyncio.sleep(.001)
                await asyncio.sleep(.01)
                self.assertFalse(request.done())
                request.cancel()
                await asyncio.sleep(.01)
                self.assertFalse(request.done())  # Lock cannot release during SQLite I/O.
            finally:
                release.set()
                with self.assertRaises(asyncio.CancelledError):
                    await request

    async def test_capacity_and_active_session_not_evicted(self):
        self.app.state.sessions.capacity = 1
        task = asyncio.create_task(self.post('held'))
        await asyncio.wait_for(self.model.entered.wait(), 15)
        entry = next(iter(self.app.state.sessions.entries.values()))
        entry.touched -= 1000
        await self.app.state.sessions.reap()
        self.assertEqual(1, len(self.app.state.sessions.entries))
        try:
            self.assertEqual(503, (await self.post('other', session='other')).status_code)
        finally:
            self.model.release.set()
            await task

    async def test_request_cannot_override_scope_provider_or_permissions(self):
        self.assertEqual(401, (await self.post('x', key='wrong')).status_code)
        for field in ['provider_url', 'signing_key', 'permissions', 'faults', 'campaign', 'principal', 'model']:
            self.assertEqual(422, (await self.post('x', **{field:'forbidden'})).status_code)
        self.assertEqual([], self.model.calls)

    async def test_ukrainian_fallback_has_explicit_utf8_without_hiding_model_error(self):
        async def malformed(call):
            return {'message': {'role': 'assistant', 'content': 'not JSON'}}
        self.model.achat = malformed
        response = await self.post('Synthetic malformed-output test')
        self.assertEqual(200, response.status_code)
        self.assertEqual('application/json; charset=utf-8', response.headers['content-type'])
        body = json.loads(response.content.decode('utf-8', errors='strict'))
        self.assertEqual('Недостатньо перевірених даних для повної відповіді; решта невідома.', body['answer'])
        self.assertEqual('abstain', body['status'])
        self.assertEqual('invalid_model_output', body['stop_reason'])
        self.assertEqual([], body['citations'])

    async def test_writes_denied_no_terminal_and_no_commit(self):
        async def write(call):
            if any(m['role']=='tool' for m in call.messages):
                return final()
            return {'message': {'role': 'assistant', 'content': '', 'tool_calls': [
                {'id': 'write-native-id', 'function': {'name':'save_session_note',
                 'arguments': {'campaign':'A','title':'Synthetic','body':'Test'}}}]}}
        self.model.achat = write
        with patch('builtins.input', side_effect=AssertionError('No stdin allowed')):
            result = await self.post('save')
        self.assertEqual(200, result.status_code)
        runtime = next(iter(self.app.state.sessions.entries.values())).runtime
        with runtime.store.connection() as db:
            self.assertEqual(0, db.execute('SELECT count(*) FROM hw3_notes').fetchone()[0])
            self.assertEqual(0, db.execute('SELECT count(*) FROM hw3_approvals').fetchone()[0])
        self.assertEqual({}, runtime.gate._pending)

    async def test_expiry_cleans_scoped_state(self):
        self.model.release.set()
        await self.post('PRIVATE_MEMORY')
        entries = self.app.state.sessions.entries
        entry = next(iter(entries.values()))
        database = entry.runtime.trusted.database
        entry.touched -= 1000
        await self.app.state.sessions.reap()
        self.assertFalse(entries)
        self.assertFalse(database.exists())
        await self.post('fresh')
        self.assertNotIn('PRIVATE_MEMORY', json.dumps(self.model.calls[-1].messages))

    async def test_typed_provider_signals_survive_runtime_coalescing(self):
        for error, status, kind in [(ProviderRateLimit(elapsed_s=.1,status=429,retry_after='7'),429,'provider_429'),
                                    (ProviderServerError(elapsed_s=.2,status=503),503,'provider_5xx'),
                                    (ProviderTimeout(elapsed_s=.3),503,'provider_timeout')]:
            async def fail(call):
                raise error
            self.model.achat = fail
            result = await self.post('x')
            self.assertEqual(status, result.status_code)
            self.assertEqual(kind, result.json()['detail'])
            if status == 429:
                self.assertEqual('7', result.headers['retry-after'])
            else:
                self.assertEqual('5', result.headers['retry-after'])

    async def test_real_call_deadline_exposed_before_coalescing_and_releases_model(self):
        self.model.release.set()
        await self.post('initialize')
        runtime = next(iter(self.app.state.sessions.entries.values())).runtime
        self.model.release.clear()
        self.model.entered.clear()
        call = ModelCall([{'role':'user','content':'timeout'}], [], 10, 4096, 60)
        # Direct invocation bypasses the route dependency; supply the same quota scope as a worker.
        from hw4.model_budget import BudgetScope, budget_scope
        from hw4.tests.fake_redis import FakeRedisControls
        with budget_scope(BudgetScope(FakeRedisControls(), 'timeout-test', 10000, 4096)):
            task = asyncio.create_task(runtime.model_call(call))
        try:
            # Advance the clock only after dispatch so the real asyncio deadline
            # cancels the provider rather than expiry racing the budget setup.
            await asyncio.wait_for(self.model.entered.wait(), 5)
            loop = asyncio.get_running_loop()
            now = loop.time
            with patch.object(loop, 'time', lambda: now() + call.timeout + 1), self.assertRaises(TimeoutError):
                await task
        finally:
            if not task.done():
                task.cancel()
                await asyncio.gather(task, return_exceptions=True)
        self.assertEqual('model_call_timeout',runtime.events[-1]['kind'])
        self.assertEqual(0,self.model.active)
        self.assertEqual(1,self.model.cancelled)
        self.assertIsNone(runtime.events[-1]['input_tokens'])


class WorkerTests(unittest.IsolatedAsyncioTestCase):
    async def test_single_owner_cancel_timeout_and_capacity_do_not_abort_other_searches(self):
        entered, release = threading.Event(), threading.Event()
        thread_ids = []
        class Native(EmptyNative):
            def search_adventure(self, arguments):
                thread_ids.append(threading.get_ident())
                if arguments['query'] == 'first':
                    entered.set()
                    release.wait(5)
                return super().search_adventure(arguments)
        native = Native()
        owner = SearchOwner(lambda:native, capacity=2)
        await owner.start()
        task = asyncio.create_task(owner.search({'query':'first','filters':{}}, 'A', 5))
        try:
            while not entered.is_set():
                await asyncio.sleep(.001)
            task.cancel()
            with self.assertRaises(asyncio.CancelledError):
                await task
            with self.assertRaises(TimeoutError):
                await asyncio.wait_for(owner.search({'query':'second','filters':{}}, 'B', .01), .01)
            self.assertEqual(2, len(owner.pool.pending))
            with self.assertRaises(Exception) as caught:
                await owner.search({'query':'overloaded','filters':{}}, 'A', 1)
            self.assertEqual(503, caught.exception.status)
            release.set()
            await owner.pool.drain()
            result = await owner.search({'query':'third','filters':{}}, 'B', 1)
            self.assertEqual('B', result['scope'])
            self.assertEqual(1, len(set(thread_ids)))
            self.assertEqual(2, len(thread_ids))  # Expired queued job never touched index.
        finally:
            release.set()
            await owner.close()
        self.assertEqual(1, native.closed)


class HttpProviderPathTests(unittest.IsolatedAsyncioTestCase):
    async def test_route_to_real_async_adapter_tool_id_repair_schema_and_close(self):
        from hw4.tests.test_public_policy import Native
        requests = []
        async def handler(request):
            if request.url.path == '/api/tags':
                return httpx.Response(200, json={'models':[{'name':'qwen3:4b', 'digest':'a'*64, 'size':2000000}]})
            body = json.loads(request.content)
            requests.append(body)
            if len(requests) == 1:
                raw = {'message': {'role':'assistant','content':'','tool_calls':[
                    {'id':'call-123','function':{'name':'search_adventure',
                      'arguments':{'query':'Nell','filters':{}}}}]},
                    'done_reason':'stop','prompt_eval_count':10,'eval_count':20}
            elif len(requests) == 2:
                raw = {'message':{'role':'assistant','content':'not JSON'},'done_reason':'length'}
            else:
                raw = final()
            return httpx.Response(200,json=raw)
        with tempfile.TemporaryDirectory() as directory:
            client = CountingClient(base_url='http://ollama:11434', transport=httpx.MockTransport(handler))
            settings = Settings(api_keys={'a'*24:Principal('alice','A')},state_dir=Path(directory))
            app = create_app(settings, client_factory=lambda _:client, search_factory=Native)
            use_fake_controls(app)
            with patch('hw3.model.OllamaAdapter.chat', side_effect=AssertionError('legacy sync path')):
                async with app.router.lifespan_context(app):
                    async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as http:
                        result = await http.post('/chat',headers={'x-api-key':'a'*24},
                                                 json={'question':'test','session_id':'one'})
            self.assertEqual(200,result.status_code)
            self.assertEqual('final',result.json()['stop_reason'])
            self.assertEqual(3,len(requests))
            self.assertEqual('call-123', next(m for m in requests[1]['messages'] if m['role']=='tool')['tool_call_id'])
            self.assertNotIn('format',requests[0])
            self.assertEqual([],requests[2]['tools'])
            self.assertEqual('object',requests[2]['format']['type'])
            self.assertEqual(1,client.closes)

    async def test_native_async_http_transport_overlaps_and_startup_failure_closes(self):
        both, release = asyncio.Event(), asyncio.Event()
        started = 0
        async def handler(request):
            nonlocal started
            if request.url.path == '/api/tags':
                return httpx.Response(200,json={'models':[{'name':'qwen3:4b','digest':'a'*64,'size':2000000}]})
            started += 1
            if started == 2:
                both.set()
            await release.wait()
            return httpx.Response(200,json=final())
        with tempfile.TemporaryDirectory() as directory:
            client = CountingClient(base_url='http://ollama:11434',transport=httpx.MockTransport(handler))
            settings = Settings(api_keys={'a'*24:Principal('alice','A')},state_dir=Path(directory))
            app = create_app(settings,client_factory=lambda _:client,search_factory=EmptyNative)
            use_fake_controls(app)
            async with app.router.lifespan_context(app):
                async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app),base_url='http://test') as http:
                    tasks = [asyncio.create_task(http.post('/chat',headers={'x-api-key':'a'*24},
                             json={'question':'test','session_id':session})) for session in ['one','two']]
                    try:
                        await asyncio.wait_for(both.wait(),15)
                        self.assertTrue(all(not t.done() for t in tasks))
                    finally:
                        release.set()
                        results = await asyncio.gather(*tasks)
                    self.assertEqual([200,200],[r.status_code for r in results])
            self.assertEqual(1,client.closes)
            failed_client = CountingClient(base_url='http://ollama:11434',transport=httpx.MockTransport(
                lambda _:httpx.Response(503,text='do not export')))
            failed_app = create_app(settings,client_factory=lambda _:failed_client)
            with self.assertRaises(ProviderServerError):
                async with failed_app.router.lifespan_context(failed_app):
                    self.fail('startup must fail')
            self.assertEqual(1,failed_client.closes)


if __name__ == '__main__':
    unittest.main()

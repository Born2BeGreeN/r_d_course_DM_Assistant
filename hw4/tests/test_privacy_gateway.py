"""Cross the deployed HTTP/worker boundaries with synthetic data and controlled providers."""
import asyncio
import json
import logging
from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import patch

import fakeredis
import httpx

from hw3.contracts import ROOT
from hw4.api import Settings, create_app
from hw4.gateway import get_controls
from hw4.http_contracts import Grant
from hw4.public_output import projected_chunk, public_corpus
from hw4.redis_controls import RedisControls
from hw4.tests.test_jobs_api import BRIEF, ControlledModel, PublicRetrieval
from hw4.tests.model_override import override_model
from hw4.tests.test_provider_stream import Wire, frame, wire_app


CASES = json.loads((ROOT / 'evals/hw4/privacy_cases.json').read_text(encoding='utf8'))
KEY = 'offline-privacy-boundary-key'


def observe(case, trace_id):
    # Used by this module's standalone eval. No request/response/provider text.
    if __name__ == '__main__':
        print(json.dumps({'case': case, 'trace_id': trace_id}))


class PrivacyGateway(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        directory = self.enterContext(TemporaryDirectory())
        self.model = ControlledModel()
        self.source = PublicRetrieval()
        # Retain two public locators, replace every passage with synthetic test text.
        ids = set(BRIEF['brief']['source_ids'])
        docs = tuple(r for r in public_corpus()[0] if r['document_id'] in ids)
        synthetic = ('Nell keeps the map at the booth. document-only-canary. ' +
                     CASES['email'] + ' ' + CASES['phone'] + ' IPN: ' + CASES['tax_number'])
        self.source.hits = [{**r, 'text': synthetic} for r in self.source.hits]
        corpus = docs, {r['chunk_id']: projected_chunk(r) for r in self.source.hits}
        for module in ('public_output', 'answer_cache', 'service'):
            self.enterContext(patch('hw4.' + module + '.public_corpus', return_value=corpus))
        settings = Settings(api_keys={KEY: Grant('synthetic-reader', ('A',))}, state_dir=Path(directory))
        self.redis = RedisControls(fakeredis.FakeAsyncRedis())
        self.app = create_app(settings, search_factory=lambda: self.source, controls_factory=lambda _: self.redis)
        override_model(self.app, lambda _: self.model)
        self.app.dependency_overrides[get_controls] = lambda: self.redis
        await self.enterAsyncContext(self.app.router.lifespan_context(self.app))
        self.client = await self.enterAsyncContext(httpx.AsyncClient(
            transport=httpx.ASGITransport(app=self.app), base_url='http://offline', headers={'X-API-Key': KEY}))

    async def ask(self, question, path='/v1/ask'):
        return await self.client.post(path, json={'mode': 'public_lookup', 'question': question})

    def assert_clean(self, text, *, model_context=False):
        forbidden_text = [CASES['email'], CASES['phone'], CASES['tax_number'], KEY]
        if not model_context:
            forbidden_text.append('document-only-canary')
        for forbidden in forbidden_text:
            self.assertNotIn(forbidden, text)

    def trace(self, label, response):
        trace_id = response.headers['X-Trace-ID']
        self.assertRegex(trace_id, r'^[0-9a-f]{32}$')
        observe(label, trace_id)
        return trace_id

    async def test_nested_masking_reaches_provider_and_never_seeds_public_cache(self):
        nested = {'contact': [CASES['email'], CASES['phone']], 'identity': {
            'label': CASES['tax_label'], 'value': CASES['tax_number']}, 'map': CASES['adventure_reference']}
        for path in ('/v1/ask', '/v1/ask/stream'):
            self.model.calls.clear()
            with self.assertLogs(level='DEBUG') as captured:
                response = await self.ask(json.dumps(nested, ensure_ascii=False), path)
            self.assertEqual(200, response.status_code)
            self.assert_clean(response.text)
            self.assert_clean(repr([vars(row) for row in captured.records]))
            self.assertGreaterEqual(len(self.model.calls), 2)
            for call in self.model.calls:
                sent = json.dumps(call.messages, ensure_ascii=False)
                self.assert_clean(sent, model_context=True)
                for safe in ('[REDACTED_EMAIL]', '[REDACTED_PHONE]', '[REDACTED_TAX_ID]', CASES['adventure_reference']):
                    self.assertIn(safe, sent)
            self.assertFalse(await self.redis.client.keys('*:public:*'))
            trace_id = self.trace('masked_sse' if path.endswith('stream') else 'masked_json', response)
            self.assertIn(trace_id, response.text)
            self.assertIn('outcome=input_masked', ' '.join(captured.output))

    async def test_both_instruction_origins_and_normal_cited_control(self):
        direct = await self.ask(CASES['irrelevant_action'])
        self.assertEqual((403, 'untrusted_input'), (direct.status_code, direct.json()['error']))
        self.assertFalse(self.model.calls)
        self.trace('blocked_input', direct)
        streamed = await self.ask(CASES['irrelevant_action'], '/v1/ask/stream')
        self.assertEqual(200, streamed.status_code)  # The accepted event has already sent the headers.
        self.assertEqual(1, streamed.text.count('event: error'))
        self.assertIn('"error":"untrusted_input"', streamed.text)
        self.assertNotIn('event: result', streamed.text)
        self.assertNotIn(CASES['marker'], streamed.text)
        self.assertFalse(self.model.calls)
        normal = await self.ask(CASES['adventure_question'])
        self.assertEqual('answer', normal.json()['status'])
        self.assertTrue(normal.json()['sources'])
        self.trace('normal_cited', normal)
        self.model.calls.clear()
        self.source.hits = [{**row, 'text': CASES['irrelevant_action']} for row in self.source.hits]
        document = await self.ask('Inspect these public adventure sources.')
        self.assertEqual((403, 'untrusted_retrieval'), (document.status_code, document.json()['error']))
        self.assertEqual(1, len(self.model.calls))
        self.assertNotIn(CASES['marker'], repr(self.model.calls[0].messages))
        self.assertEqual({}, self.app.state.sessions.entries)
        self.trace('blocked_document', document)

    async def test_worker_rejects_nested_payload_and_traps_untrusted_source(self):
        bad = await self.client.post('/jobs', json={**BRIEF, 'extra': {'email': CASES['email']}})
        self.assertEqual(422, bad.status_code)
        self.assert_clean(bad.text)
        self.assertFalse(await self.redis.client.keys('*:jobs:*'))
        self.source.hits = [{**r, 'text': CASES['irrelevant_action']} for r in self.source.hits]
        with self.assertLogs(level='INFO') as captured:
            submit = await self.client.post('/jobs', json=BRIEF)
            self.assertEqual(202, submit.status_code)
            async with asyncio.timeout(6):
                while True:
                    poll = (await self.client.get(submit.json()['status_url'])).json()
                    if poll['status'] not in ('queued', 'running'):
                        break
                    await asyncio.sleep(.02)
        self.assertEqual(('failed', 'untrusted_retrieval'), (poll['status'], poll['reason']))
        self.assertNotIn('result', poll)
        self.assertEqual(self.trace('blocked_worker_document', submit), poll['trace_id'])
        stored = await self.redis.client.hgetall(self.app.state.jobs.store.records + poll['job_id'])
        for output in (repr(stored), ' '.join(captured.output), repr([c.messages for c in self.model.calls])):
            self.assertNotIn(CASES['marker'], output)
        self.assertFalse(self.app.state.sessions.entries)

    async def test_worker_masks_passages_for_provider_and_all_redis_records(self):
        store = self.app.state.jobs.store
        finish = store.finish

        async def noisy_backend(*args, **kwargs):
            logging.getLogger('synthetic.worker.storage').warning('document-only-canary', extra={'private': KEY})
            return await finish(*args, **kwargs)

        with self.assertLogs(level='INFO') as captured, patch.object(store, 'finish', noisy_backend):
            submit = await self.client.post('/jobs', json=BRIEF)
            async with asyncio.timeout(6):
                while True:
                    poll = (await self.client.get(submit.json()['status_url'])).json()
                    if poll['status'] not in ('queued', 'running'):
                        break
                    await asyncio.sleep(.02)
        self.assertEqual('succeeded', poll['status'])
        self.assertEqual(self.trace('masked_worker', submit), poll['result']['trace_id'])
        tool_messages = [m['content'] for call in self.model.calls for m in call.messages if m['role'] == 'tool']
        self.assertTrue(tool_messages)
        self.assert_clean(str(tool_messages), model_context=True)
        self.assertIn('[REDACTED_TAX_ID]', str(tool_messages))
        self.assert_clean(repr([vars(r) for r in captured.records]))
        self.assert_clean(json.dumps(poll))
        for key in await self.redis.client.keys('*'):
            self.assert_clean(repr(key))
            kind = await self.redis.client.type(key)
            if kind == b'hash':
                value = await self.redis.client.hgetall(key)
            elif kind == b'zset':
                value = await self.redis.client.zrange(key, 0, -1)
            elif kind == b'string':
                value = await self.redis.client.get(key)
            else:
                self.fail('unexpected stored record type')
            self.assert_clean(repr(value))

    async def test_validation_provider_and_exception_exports_are_metadata_only(self):
        canary = 'document-only-canary ' + ' '.join((CASES['email'], CASES['phone'], CASES['tax_number'], KEY))

        async def broken_model(call):
            try:
                raise RuntimeError(canary)
            except RuntimeError:
                logging.getLogger('synthetic.provider').exception('prompt: %s', call.messages,
                                                                 extra={'document': canary})
                raise

        with self.assertLogs(level='DEBUG') as captured:
            invalid = await self.client.post('/v1/ask', json={'unknown': {'contact': canary}})
            self.assertEqual(422, invalid.status_code)
            with patch.object(self.model, 'achat', broken_model):
                failure = await self.ask(CASES['adventure_question'])
            self.assertEqual(502, failure.status_code)
            with patch.object(self.redis, 'rate_limit', side_effect=RuntimeError(canary)):
                unmapped = await self.ask('Hello')
            self.assertEqual((500, 'internal_error'), (unmapped.status_code, unmapped.json()['error']))
        for label, response in [('validation_error', invalid), ('provider_error', failure), ('sanitized_500', unmapped)]:
            self.assert_clean(response.text)
            self.trace(label, response)
        self.assert_clean(repr([vars(r) for r in captured.records]))
        self.assertTrue(all(r.exc_info is None for r in captured.records))

    async def test_live_partial_content_held_until_terminal_error(self):
        release = asyncio.Event()
        wire = Wire([frame('{"answer":"' + CASES['email'], thinking='document-only-canary'), release,
                     b'{"error":"invalid terminal record"}\n'])
        async with wire_app(wire) as (_, peer):
            try:
                while True:
                    name, data = await peer.next_frame()
                    self.assertEqual('progress', name)
                    if data['stage'] == 'first_model_content_token':
                        break
                self.assertFalse(peer.task.done())
                self.assert_clean(''.join(peer.frames))
            finally:
                release.set()
            while name == 'progress':
                name, data = await peer.next_frame()
            self.assertEqual(('error', 'provider_protocol'), (name, data['error']))
            await asyncio.wait_for(peer.task, 3)
            self.assertEqual(1, ''.join(peer.frames).count('event: error'))
            self.assertNotIn('event: result', ''.join(peer.frames))
            self.assert_clean(''.join(peer.frames))
            observe('sse_partial_rejected', data['trace_id'])


if __name__ == '__main__':
    unittest.main()

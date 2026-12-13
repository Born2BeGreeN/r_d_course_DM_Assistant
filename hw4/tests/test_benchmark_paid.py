"""Offline cap and usage tests. All credentials, usage and provider responses are synthetic."""
import asyncio
from datetime import datetime, timezone
import json
from pathlib import Path
import tempfile
import threading
import unittest
from unittest.mock import patch

import httpx

from hw3.model import CostBudgetExceeded
from hw3.model_call import ModelCall
from hw3.openai_adapter import DollarBudget, MODEL
from hw3.runtime_agent import DEFAULT_LIMITS
from hw4.benchmark_paid import PaidComparison, authorized_cap, measured_charge
from hw4.model_budget import BudgetScope, BudgetedModel, budget_scope
from hw4.observability import Observability
from hw4.provider import ProviderCancelled, ProviderError, ProviderProtocolError, ProviderTimeout
from hw4.tests.fake_redis import FakeRedisControls


class PaidBenchmarkTests(unittest.IsolatedAsyncioTestCase):
    async def test_published_tariff_is_verified_before_paid_dispatch(self):
        from hw4.benchmark_paid import verify_published_tariff
        page = (MODEL + ' 128,000 context window\n### Text tokens\n'
                '| Input | $0.15 | 1M tokens |\n| Cached input | $0.075 | 1M tokens |\n'
                '| Output | $0.60 | 1M tokens |\n## Next section')
        for changed in (False, True):
            html = page.replace('$0.15', '$0.50') if changed else page
            async with httpx.AsyncClient(transport=httpx.MockTransport(
                    lambda _: httpx.Response(200, text=html))) as client:
                if changed:
                    with self.assertRaisesRegex(ValueError, 'paid_tariff_unverified'):
                        await verify_published_tariff(client)
                else:
                    proof = await verify_published_tariff(client)
                    self.assertEqual(len(proof['sha256']),64)

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.addCleanup(self.temp.cleanup)
        self.directory = Path(self.temp.name)
        self.path = self.directory/'test-only.sqlite3'
        self.budget = DollarBudget(self.path, authorized_cap('0.020'))
        self.paid = PaidComparison(self.directory,self.budget,'synthetic-only','2026-12-13')
        self.call = ModelCall([{'role':'user','content':'public fixture'}],[],100,4096,5)
        self.obs = Observability(self.directory)

    async def test_cap_precedes_concurrent_dispatch_and_unknown_holds_survive_reopen(self):
        reached = asyncio.Event()
        release = asyncio.Event()
        calls = 0
        async def handler(request):
            nonlocal calls
            calls += 1
            reached.set()
            await release.wait()
            raise httpx.ReadTimeout('unavailable')
        async with httpx.AsyncClient(transport=httpx.MockTransport(handler),base_url='https://example.invalid') as client:
            self.paid.client = client
            with self.obs.bind('a'*32,'ask'):
                first = asyncio.create_task(self.paid.achat(self.call))
                await asyncio.wait_for(reached.wait(),1)
                with self.assertRaises(CostBudgetExceeded):
                    await self.paid.achat(self.call)
                release.set()
                with self.assertRaises(ProviderTimeout) as failed:
                    await first
                self.assertIsNone(failed.exception.signal['status'])
        self.assertEqual(calls,1)
        row = json.loads((self.directory/'billing.jsonl').read_text())
        self.assertEqual(row['retained_nano_usd'],128000*150+100*600)
        self.assertIsNone(row['charge_nano_usd'])
        self.assertIsNone(row['input_tokens'])
        reopened = DollarBudget(self.path, authorized_cap('0.020'))
        with self.assertRaises(CostBudgetExceeded):
            reopened.reserve(100)
        with self.assertRaises(ValueError):
            DollarBudget(self.path, authorized_cap('0.030'))

    async def test_true_usage_from_stream_and_cached_split_charged_once(self):
        stats = {'prompt_tokens':100,'completion_tokens':10,'prompt_tokens_details':{'cached_tokens':80}}
        payload = [{'model':MODEL,'choices':[{'index':0,'delta':{'content':'ok'},'finish_reason':'stop'}]},
                   {'model':MODEL,'choices':[],'usage':stats}]
        wire = ''.join('data: '+json.dumps(p)+'\n\n' for p in payload)+'data: [DONE]\n\n'
        async def peer(request):
            body = json.loads(request.content)
            self.assertEqual((MODEL,'default',False,True),
                             (body['model'],body['service_tier'],body['store'],body['stream_options']['include_usage']))
            self.assertEqual(body['max_tokens'], self.call.max_output)
            for key in ('stream', 'service_tier', 'n', 'store', 'stream_options', 'model', 'temperature'):
                self.assertEqual(body[key], self.paid.generation[key])
            return httpx.Response(200,content=wire)
        async with httpx.AsyncClient(transport=httpx.MockTransport(peer),base_url='https://example.invalid') as client:
            self.paid.client = client
            with self.obs.bind('c'*32,'ask'):
                result = await self.paid.achat(self.call)
        row = json.loads((self.directory/'billing.jsonl').read_text())
        self.assertEqual((100,80,10,15_000,0),
                         tuple(row[k] for k in ('input_tokens','cached_input_tokens','output_tokens','charge_nano_usd','retained_nano_usd')))
        self.assertEqual(result['message']['content'],'ok')
        self.assertGreaterEqual(result['_transport']['first_content_s'], 0)
        self.assertEqual(self.paid.generation['max_output'], DEFAULT_LIMITS['output_tokens'])
        self.assertEqual(self.paid.generation['context'], self.paid.options.context)
        self.assertEqual(self.budget.summary()['measured_usd'],0.000015)
        self.assertNotIn('ok',row)

    async def check_interrupted_stream(self, tail, expected_error):
        reached_usage = asyncio.Event()
        release = asyncio.Event()
        class InterruptedStream(httpx.AsyncByteStream):
            async def __aiter__(self):
                choice = {'index':0, 'delta':{'content':'synthetic control'}, 'finish_reason':'stop'}
                for frame in ({'model':MODEL, 'choices':[choice]},
                              {'model':MODEL, 'choices':[], 'usage':{'prompt_tokens':120, 'completion_tokens':8,
                                                                   'prompt_tokens_details':{'cached_tokens':20}}}):
                    yield ('data: '+json.dumps(frame)+'\n\n').encode()
                reached_usage.set()
                await release.wait()
                if isinstance(tail, Exception):
                    raise tail
                yield tail
        async def peer(request):
            return httpx.Response(200, stream=InterruptedStream())
        controls = FakeRedisControls()
        self.addAsyncCleanup(controls.close)
        model = BudgetedModel(self.paid)
        scope = BudgetScope(controls, 'synthetic-bench', 200_000, 4096)
        trace = 'f'*32
        async with httpx.AsyncClient(transport=httpx.MockTransport(peer),base_url='https://example.invalid') as client:
            self.paid.client = client
            with self.obs.bind(trace, 'stream'), budget_scope(scope):
                work = asyncio.create_task(model.achat(self.call))
                await asyncio.wait_for(reached_usage.wait(), 3)
                self.assertEqual(128_000+self.call.max_output, await controls.used(scope.key_id))
                if tail is None:
                    work.cancel()
                else:
                    release.set()
                with self.assertRaises(expected_error) as failure:
                    await work
        if isinstance(failure.exception, ProviderCancelled):
            self.assertEqual(failure.exception.status, 200)
            self.assertEqual(failure.exception.usage, {'input_tokens':120, 'output_tokens':8})
        else:
            self.assertEqual([failure.exception.signal[k] for k in ('status','input_tokens','output_tokens')],
                             [200,120,8])
        row = json.loads((self.directory/'billing.jsonl').read_text())
        self.assertEqual((120,20,8,21_300,0), tuple(row[k] for k in
                         ('input_tokens','cached_input_tokens','output_tokens','charge_nano_usd','retained_nano_usd')))
        self.assertEqual(128, await controls.used(scope.key_id))
        span, = [s for s in self.obs.trace(trace) if s['stage'] == 'model']
        self.assertEqual([span[k] for k in ('provider_status','input_tokens','output_tokens')], [200,120,8])

    async def test_cancel_after_usage_preserves_real_counts_and_settles_once(self):
        await self.check_interrupted_stream(None, ProviderCancelled)

    async def test_corrupt_or_truncated_stream_keeps_measured_usage_without_publishing(self):
        await self.check_interrupted_stream(b'data: {broken\n\n', ProviderProtocolError)

    async def test_disconnect_after_measured_usage_preserves_http_status(self):
        await self.check_interrupted_stream(httpx.ReadError('offline-only'), ProviderError)

    async def test_eof_after_usage_but_without_done_is_incomplete(self):
        await self.check_interrupted_stream(b'', ProviderProtocolError)

    async def test_cancel_during_sqlite_reserve_refunds_without_sending(self):
        started, release = asyncio.Event(), threading.Event()
        loop = asyncio.get_running_loop()
        reserve = self.paid.reserve
        def hold_reserve(*args):
            result = reserve(*args)
            loop.call_soon_threadsafe(started.set)
            if not release.wait(timeout=5):
                raise TimeoutError('test_release_missing')
            return result
        def unexpected_request(request):
            self.fail('cancelled reservation reached the model')
        async with httpx.AsyncClient(transport=httpx.MockTransport(unexpected_request),
                                     base_url='https://example.invalid') as client:
            self.paid.client = client
            with self.obs.bind('a'*32, 'ask'), patch.object(self.paid, 'reserve', hold_reserve):
                work = asyncio.create_task(self.paid.achat(self.call))
                try:
                    await asyncio.wait_for(started.wait(), 3)
                    work.cancel()
                finally:
                    release.set()
                with self.assertRaises(asyncio.CancelledError):
                    await work
        row = json.loads((self.directory/'billing.jsonl').read_text())
        self.assertEqual((False,0,0), (row['dispatched'],row['charge_nano_usd'],row['retained_nano_usd']))
        self.assertEqual(0, self.budget.summary()['unknown_reserved_usd'])

    def test_invalid_tariffs_and_missing_usage_never_authorize_a_charge(self):
        for cap in ('0','-2','NaN','Infinity','0.00000000001','1.1'):
            with self.assertRaises(ValueError):
                authorized_cap(cap)
        with self.assertRaises(ValueError):
            PaidComparison.from_cli(self.directory,'0.20','1900-01-01')
        with patch.dict('os.environ',{},clear=True), self.assertRaises(ValueError):
            PaidComparison.from_cli(self.directory,'0.20',datetime.now(timezone.utc).date().isoformat())
        for detail in (None,[],{'cached_tokens':101},{}):
            self.assertIsNone(measured_charge({'prompt_tokens':100,'completion_tokens':5,
                                                'prompt_tokens_details':detail},100))

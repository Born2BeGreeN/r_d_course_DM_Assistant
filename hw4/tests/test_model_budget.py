"""Offline worker/model tests at the same quota boundary used by every gateway turn."""
import asyncio
from pathlib import Path
import tempfile
import unittest
from types import SimpleNamespace
from unittest.mock import AsyncMock

import httpx

from hw3.model_call import ModelCall
from hw4.model_budget import BudgetScope, BudgetedModel, budget_scope
from hw4.observability import Observability
from hw4.provider import ProviderServerError, ProviderTimeout
from hw4.redis_controls import BudgetExceeded, ControlsUnavailable
from hw4.tests.fake_redis import FakeRedisControls
from hw4.tests.model_override import override_model


class ModelBudgetTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.backend = FakeRedisControls()
        self.call = ModelCall([{'role':'user', 'content':'sample'}], [], 100, 8192, 3)
        self.model = SimpleNamespace(achat=AsyncMock(), identity='local')
        self.gateway = BudgetedModel(self.model)
        self.scope = BudgetScope(self.backend, 'first-key', 4200, 4096)

    async def test_worker_requires_trusted_scope(self):
        with self.assertRaises(ControlsUnavailable):
            await self.gateway.achat(self.call)
        self.model.achat.assert_not_awaited()

    async def test_http_planner_cannot_repair_without_a_second_reservation(self):
        from hw4.api import Settings, create_app
        from hw4.gateway import get_controls
        from hw4.service import Principal
        from hw4.tests.test_async_seam import EmptyNative

        # A malformed model reply triggers the actual HW3 planner's JSON repair turn.
        # There is room for one 4096 + 1536 hold, but not for a second after usage of 7.
        fake = FakeRedisControls(clock=lambda: 86400 - 28 + 0.2)
        self.model.identity = {'tag': 'local-test', 'digest': 'f' * 64}
        self.model.achat.return_value = {'message': {'role': 'assistant', 'content': 'not valid JSON'},
                                         'done_reason': 'stop', 'prompt_eval_count': 5, 'eval_count': 2}
        key = 'synthetic-test-credential'
        with tempfile.TemporaryDirectory() as directory:
            config = Settings(api_keys={key: Principal('alice', 'A')}, daily_tokens=5632, state_dir=Path(directory))
            app = create_app(config, search_factory=EmptyNative, controls_factory=lambda _: fake)
            override_model(app, lambda _: self.model)
            app.dependency_overrides[get_controls] = lambda: fake
            async with app.router.lifespan_context(app):
                async with httpx.AsyncClient(transport=httpx.ASGITransport(app=app), base_url='http://test') as client:
                    response = await client.post('/chat', headers={'X-API-Key': key},
                                                 json={'session_id': 'repair', 'question': 'Hello'})
        self.assertEqual(429, response.status_code)
        self.assertEqual('daily_token_limit', response.json()['detail'])
        self.assertEqual('28', response.headers['retry-after'])
        self.model.achat.assert_awaited_once()
        self.assertEqual([7], list(fake.budgets.values()))

    async def test_each_attempt_gets_its_own_reservation(self):
        self.model.achat.return_value = {'prompt_eval_count': 3, 'eval_count': 1}
        with budget_scope(self.scope):
            for _ in range(2):
                await asyncio.create_task(self.gateway.achat(self.call))
            self.assertEqual(8, await self.backend.used('first-key'))
            with self.assertRaises(BudgetExceeded):
                await self.gateway.achat(self.call)
        self.assertEqual(2, self.model.achat.await_count)
        self.assertEqual(4096, self.model.achat.await_args.args[0].context)
        with budget_scope(BudgetScope(self.backend, 'second-key', 4200, 4096)):
            await self.gateway.achat(self.call)
            self.assertEqual(4, await self.backend.used('second-key'))
        with self.assertRaises(ControlsUnavailable):
            await self.gateway.achat(self.call)

    async def test_missing_or_invalid_counts_retain_the_bound(self):
        for n, raw in enumerate([{}, {'prompt_eval_count': 100}, {'prompt_eval_count': True, 'eval_count': 1},
                                 {'prompt_eval_count': 99, 'eval_count': -1}]):
            key_id = 'missing-' + str(n)
            self.model.achat.return_value = raw
            with self.subTest(raw=raw), budget_scope(BudgetScope(self.backend, key_id, 4200, 4096)):
                await self.gateway.achat(self.call)
                self.assertEqual(4196, await self.backend.used(key_id))
                with self.assertRaises(BudgetExceeded):
                    await self.gateway.achat(self.call)

    async def test_usage_on_success_and_failure_accumulates_once_per_attempt(self):
        obs = Observability(self.enterContext(tempfile.TemporaryDirectory()))
        trace = 'c' * 32
        fault = ProviderServerError(elapsed_s=.1, status=502)
        fault.signal.update(input_tokens=7, output_tokens=3)
        self.model.achat.side_effect = [fault, {'prompt_eval_count': 5, 'eval_count': 2}]
        with obs.bind(trace, 'ask'), budget_scope(BudgetScope(self.backend, 'first-key', 10000, 4096)):
            with self.assertRaises(ProviderServerError):
                await self.gateway.achat(self.call)
            await self.gateway.achat(self.call)
        attempts = [s for s in obs.trace(trace) if s['stage'] == 'model']
        self.assertEqual([(7, 3, 502), (5, 2, None)],
                         [(s['input_tokens'], s['output_tokens'], s['provider_status']) for s in attempts])
        self.assertTrue(all(s['estimated_external_usd'] is None for s in attempts))
        self.assertEqual(17, await self.backend.used('first-key'))
        self.assertEqual(0, self.gateway.active)

    async def test_uses_the_provider_context_and_rejects_an_uncapped_output(self):
        self.model.options = SimpleNamespace(context=8192)
        with budget_scope(self.scope), self.assertRaises(BudgetExceeded):
            await self.gateway.achat(self.call)
        self.assertEqual(0, await self.backend.used('first-key'))
        bad = ModelCall(self.call.messages, [], -1, 4096, 3)
        with budget_scope(self.scope), self.assertRaises(ControlsUnavailable):
            await self.gateway.achat(bad)
        self.model.achat.assert_not_awaited()

    async def test_unknown_transport_failure_retains_full_reservation(self):
        self.model.achat.side_effect = ProviderTimeout(elapsed_s=1)
        with budget_scope(self.scope), self.assertRaises(ProviderTimeout):
            await self.gateway.achat(self.call)
        self.assertEqual(4196, await self.backend.used('first-key'))

    async def test_lost_settlement_cannot_turn_provider_outage_into_a_different_error(self):
        self.backend.settle = AsyncMock(side_effect=ControlsUnavailable())
        self.model.achat.side_effect = ProviderServerError(elapsed_s=.1, status=503)
        with budget_scope(self.scope), self.assertRaises(ProviderServerError):
            await self.gateway.achat(self.call)
        self.model.achat.assert_awaited_once()
        self.backend.settle.assert_awaited_once()
        self.assertEqual(4196, await self.backend.used('first-key'))

    async def test_disconnect_after_reserve_before_dispatch_refunds_known_zero(self):
        acknowledged, release = asyncio.Event(), asyncio.Event()
        reserve = self.backend.reserve
        async def delay_ack(*args):
            handle = await reserve(*args)
            acknowledged.set()
            await release.wait()
            return handle
        self.backend.reserve = delay_ack
        with budget_scope(self.scope):
            task = asyncio.create_task(self.gateway.achat(self.call))
            await asyncio.wait_for(acknowledged.wait(), 1)
            task.cancel()
            await asyncio.sleep(0)
            task.cancel()
            self.assertEqual(4196, await self.backend.used('first-key'))
            release.set()
            with self.assertRaises(asyncio.CancelledError):
                await asyncio.wait_for(task, 1)
        self.model.achat.assert_not_awaited()
        self.assertEqual(0, await self.backend.used('first-key'))

    async def test_disconnect_during_provider_retains_bound_and_during_settle_keeps_measured_usage(self):
        for at_settlement in (False, True):
            key_id = 'settlement' if at_settlement else 'provider'
            entered, release = asyncio.Event(), asyncio.Event()
            async def call_model(_):
                if not at_settlement:
                    entered.set()
                    await release.wait()
                return {'prompt_eval_count': 17, 'eval_count': 4}
            self.model.achat.side_effect = call_model
            if at_settlement:
                settle = self.backend.settle
                async def wait_settle(*args):
                    entered.set()
                    await release.wait()
                    await settle(*args)
                self.backend.settle = wait_settle
            with budget_scope(BudgetScope(self.backend, key_id, 4200, 4096)):
                task = asyncio.create_task(self.gateway.achat(self.call))
                await asyncio.wait_for(entered.wait(), 1)
                task.cancel()
                await asyncio.sleep(0)
                self.assertEqual(4196, await self.backend.used(key_id))
                release.set()
                with self.assertRaises(asyncio.CancelledError):
                    await asyncio.wait_for(task, 1)
            self.assertEqual(21 if at_settlement else 4196, await self.backend.used(key_id))

    async def test_redis_unavailable_never_invokes_provider(self):
        self.backend.available = False
        with budget_scope(self.scope), self.assertRaises(ControlsUnavailable):
            await self.gateway.achat(self.call)
        self.model.achat.assert_not_awaited()


"""Redis job transitions, using production Lua and an in-process Redis server."""
import asyncio
import unittest
from unittest.mock import patch

from fakeredis import FakeAsyncRedis

from hw4.job_store import JobQueueFull, RedisJobStore
from hw4.redis_controls import RedisControls


OWNER = 'a' * 64
OTHER = 'b' * 64
BRIEF = '{"source_ids":["dm_redwater_nell_vey"]}'
TRACE = '0' * 32


class RedisJobStoreTests(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.clock = self.enterContext(patch('time.time', return_value=1735775995.25))
        self.client = FakeAsyncRedis()
        self.controls = RedisControls(self.client)
        self.addAsyncCleanup(self.controls.close)
        self.store = RedisJobStore(self.controls, capacity=2, retained_capacity=4, ttl_seconds=20)

    async def test_concurrent_enqueue_claim_and_owner_check(self):
        admitted = await asyncio.gather(*(self.store.enqueue(OWNER, BRIEF, TRACE) for _ in range(8)),
                                        return_exceptions=True)
        ids = {i for i in admitted if isinstance(i, str)}
        self.assertEqual(2, len(ids))
        self.assertEqual(6, sum(isinstance(i, JobQueueFull) for i in admitted))
        self.assertEqual(2, await self.client.llen(self.store.queue))
        for job_id in ids:
            own = await self.store.get(OWNER, job_id)
            self.assertEqual({'job_id': job_id, 'trace_id': TRACE, 'status': 'queued',
                              'expires_at': int(self.clock.return_value)+20}, own)
            self.assertIsNone(await self.store.get(OTHER, job_id))
        self.assertIsNone(await self.store.get(OWNER, 'f'*32))
        self.assertIsNone(await self.store.get(OWNER, 'not-an-id'))

        claims = await asyncio.gather(*(self.store.claim() for _ in range(8)))
        active, = [claim for claim in claims if claim]
        self.assertIn(active.job_id, ids)
        self.assertEqual(OWNER, active.owner)
        self.assertEqual(BRIEF, active.brief)
        self.assertEqual(TRACE, active.trace_id)
        self.assertAlmostEqual(19.75, active.remaining_seconds, places=2)
        self.assertEqual('running', (await self.store.get(OWNER, active.job_id))['status'])
        waiting, = ids - {active.job_id}
        self.assertFalse(await self.store.finish(waiting, status='failed', reason='internal_error'))
        self.assertEqual('queued', (await self.store.get(OWNER, waiting))['status'])

    async def test_restart_interrupts_only_running_and_lost_ack_is_safe(self):
        first = await self.store.enqueue(OWNER, BRIEF, TRACE)
        second = await self.store.enqueue(OTHER, BRIEF, TRACE)
        self.assertEqual(first, (await self.store.claim()).job_id)
        restart = RedisJobStore(self.controls)
        self.assertEqual(1, await restart.interrupt_running())
        self.assertEqual(0, await restart.interrupt_running())
        interrupted = await restart.get(OWNER, first)
        self.assertEqual(('interrupted','worker_interrupted'), (interrupted['status'],interrupted['reason']))
        self.assertIsNone(await self.client.hget(restart.records + first, 'brief'))
        self.assertEqual('queued', (await restart.get(OTHER, second))['status'])
        self.assertEqual(second, (await restart.claim()).job_id)

        result = {'status':'answer', 'answer':'synthetic answer', 'sources':[{'document_id':'public'}]}
        self.assertTrue(await restart.finish(second, status='succeeded', result=result))
        # A lost success acknowledgement cannot overwrite the result or trigger another claim.
        self.assertFalse(await restart.finish(second, status='failed', reason='internal_error'))
        self.assertFalse(await self.store.finish(first, status='succeeded', result=result))
        stored = await restart.get(OTHER, second)
        self.assertEqual(result, stored['result'])
        self.assertEqual(BRIEF, stored['brief'])
        self.assertIsNone(await restart.get(OWNER, second))
        self.assertIsNone(await restart.claim())

    async def test_queue_time_survives_restart_and_is_unknown_for_historical_record(self):
        first = await self.store.enqueue(OWNER, BRIEF, TRACE)
        historical = await self.store.enqueue(OTHER, BRIEF, TRACE)
        await self.client.hdel(self.store.records + historical, 'enqueued_ms')
        self.clock.return_value += 2.5
        restart = RedisJobStore(self.controls)
        self.assertEqual(2, await restart.queue_depth())
        self.assertEqual(2500, (await restart.claim()).queue_ms)
        self.assertEqual(1, await restart.queue_depth())
        await restart.finish(first, status='failed', reason='invalid_brief')
        self.assertIsNone((await restart.claim()).queue_ms)
        self.assertEqual(0, await restart.queue_depth())

    async def test_retained_record_limit_and_expiry_free_capacity(self):
        # Jobs which finish immediately still consume bounded retention capacity.
        store = RedisJobStore(self.controls, capacity=1, retained_capacity=2, ttl_seconds=5)
        for _ in range(2):
            job_id = await store.enqueue(OWNER, BRIEF, TRACE)
            await store.claim()
            self.assertTrue(await store.finish(job_id, status='failed', reason='invalid_model_output'))
            self.assertEqual('failed', (await store.get(OWNER, job_id))['status'])
        with self.assertRaises(JobQueueFull):
            await store.enqueue(OTHER, BRIEF, TRACE)
        self.clock.return_value += 6
        self.assertIsNone(await store.get(OWNER, job_id))
        self.assertFalse(await self.client.exists(store.retained))
        fresh = await store.enqueue(OTHER, BRIEF, TRACE)
        self.assertNotEqual(job_id, fresh)
        self.assertEqual(fresh, (await store.claim()).job_id)
        self.clock.return_value += 5
        self.assertFalse(await store.finish(fresh, status='failed', reason='internal_error'))
        self.assertEqual([], await self.client.keys(self.controls.prefix + ':jobs:*'))

    async def test_shorter_ttl_after_restart_cannot_drop_an_older_queued_job(self):
        older = await self.store.enqueue(OWNER, BRIEF, TRACE)
        restarted = RedisJobStore(self.controls, capacity=2, retained_capacity=4, ttl_seconds=2)
        short = await restarted.enqueue(OTHER, BRIEF, TRACE)
        self.clock.return_value += 3
        self.assertIsNone(await restarted.get(OTHER, short))
        # Stale IDs behind a live FIFO head are reclaimed before testing capacity.
        new = await restarted.enqueue(OWNER, BRIEF, TRACE)
        self.assertEqual(older, (await restarted.claim()).job_id)
        self.assertTrue(await restarted.finish(older, status='failed', reason='internal_error'))
        self.assertEqual(new, (await restarted.claim()).job_id)


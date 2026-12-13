import asyncio
import unittest
from unittest.mock import patch

from fakeredis import FakeAsyncRedis

from hw4.redis_controls import BudgetExceeded, ControlsUnavailable, RateLimited, RedisControls
from hw4.tests.fake_redis import FakeRedisControls


class RedisControlContracts(unittest.IsolatedAsyncioTestCase):
    async def asyncSetUp(self):
        self.now = 86395.75
        self.redis = FakeRedisControls(clock=lambda: self.now)

    async def test_parallel_daily_holds_and_settlement(self):
        attempts = await asyncio.gather(*(self.redis.reserve('alice', 20, 100) for _ in range(30)),
                                        return_exceptions=True)
        accepted = [r for r in attempts if not isinstance(r, Exception)]
        denied = [r for r in attempts if isinstance(r, BudgetExceeded)]
        self.assertEqual((len(accepted), len(denied)), (5, 25))
        self.assertTrue(all(r.retry_after == 5 for r in denied))
        self.assertEqual(await self.redis.used('alice'), 100)
        await self.redis.reserve('bob', 100, 100)
        await asyncio.gather(*(self.redis.settle(accepted[0], 7) for _ in range(8)))
        await self.redis.settle(accepted[1], None)
        await self.redis.settle(accepted[1], 0)
        self.assertEqual(await self.redis.used('alice'), 87)
        with self.assertRaises(ControlsUnavailable):
            await self.redis.reserve('alice', 10, 100, reservation_id=accepted[0].reservation_id)
        await self.redis.reserve('alice', 13, 100)
        self.assertEqual(await self.redis.used('bob'), 100)
        self.now = 86400.1
        await self.redis.reserve('alice', 100, 100)
        await self.redis.settle(accepted[2], 5)  # Old day.
        self.assertEqual(await self.redis.used('alice'), 100)

    async def test_actual_retry_after_does_not_slide(self):
        for _ in range(2):
            await self.redis.rate_limit('alice', 2, 60)
        with self.assertRaises(RateLimited) as first:
            await self.redis.rate_limit('alice', 2, 60)
        self.assertEqual(5, first.exception.retry_after)
        self.now += 3
        with self.assertRaises(RateLimited) as second:
            await self.redis.rate_limit('alice', 2, 60)
        self.assertEqual(2, second.exception.retry_after)
        await self.redis.rate_limit('bob', 2, 60)
        self.now = 86400
        await self.redis.rate_limit('alice', 2, 60)

    async def test_cache_ttl_is_independent_of_access(self):
        await self.redis.cache_set('a' * 64, b'payload', 3)
        self.now += 2.99
        self.assertEqual(b'payload', await self.redis.cache_get('a' * 64))
        self.now += .02
        self.assertIsNone(await self.redis.cache_get('a' * 64))
        self.redis.available = False
        with self.assertRaises(ControlsUnavailable):
            await self.redis.reserve('alice', 1, 1)


class ProductionScripts(unittest.IsolatedAsyncioTestCase):
    async def test_actual_lua_and_redis_py_against_in_process_store(self):
        clock = self.enterContext(patch('time.time', return_value=1735775995.75))  # Five seconds to UTC midnight.
        client = FakeAsyncRedis()
        controls = RedisControls(client)
        self.addAsyncCleanup(controls.close)
        results = await asyncio.gather(*(controls.reserve('shared', 25, 100) for _ in range(12)),
                                       return_exceptions=True)
        denied = [r for r in results if isinstance(r, BudgetExceeded)]
        accepted = [r for r in results if not isinstance(r, BaseException)]
        self.assertEqual((len(accepted), len(denied)), (4, 8))
        independent = await controls.reserve('independent', 100, 100)
        await asyncio.gather(*(controls.settle(accepted[0], 5) for _ in range(4)))
        await controls.settle(accepted[1], None)
        await controls.settle(accepted[1], 0)
        bucket = f'hw4:v1:tokens:shared:{accepted[0].day}'
        self.assertEqual(b'80', await client.hget(bucket, 'used'))
        self.assertEqual((accepted[0].day + 2) * 86400, await client.expiretime(bucket))
        self.assertEqual(b'100', await client.hget(f'hw4:v1:tokens:independent:{independent.day}', 'used'))
        rate_window = 86400
        await controls.rate_limit('metered', 1, rate_window)
        with self.assertRaises(RateLimited) as limited:
            await controls.rate_limit('metered', 1, rate_window)
        self.assertEqual(5, limited.exception.retry_after)
        self.assertEqual(5, denied[0].retry_after)
        key = f'hw4:v1:rate:metered:{rate_window}:{accepted[0].day}'
        self.assertEqual(b'2', await client.get(key))
        self.assertEqual((accepted[0].day + 1) * 86400, await client.expiretime(key))
        await controls.cache_set('a'*64, b'payload', 60)
        self.assertEqual(b'payload', await controls.cache_get('a'*64))
        self.assertIn(await client.ttl(controls.cache_key('a'*64)), (59, 60))
        clock.return_value += 5
        await controls.rate_limit('metered', 1, rate_window)
        self.assertFalse(await client.exists(key))
        new_day = await controls.reserve('shared', 100, 100)
        await controls.settle(accepted[2], 0)
        self.assertEqual(b'55', await client.hget(bucket, 'used'))
        self.assertEqual(b'100', await client.hget(f'hw4:v1:tokens:shared:{new_day.day}', 'used'))


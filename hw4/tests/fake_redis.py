"""In-process semantic test double for HW4 controls; never used by production."""
import asyncio
from math import floor
import time
from uuid import uuid4

from fakeredis import FakeAsyncRedis

from hw4.redis_controls import (
    BudgetExceeded, ControlsUnavailable, RateLimited, RedisControls, Reservation, key_part, positive,
)


def use_fake_controls(app, *, clock=time.time):
    from hw4.gateway import get_controls
    controls = FakeRedisControls(clock)

    async def override():
        return controls

    app.dependency_overrides[get_controls] = override
    app.state.controls_factory = lambda _: controls
    return controls


class FakeRedisControls(RedisControls):
    def __init__(self, clock=time.time):
        super().__init__(FakeAsyncRedis())
        self.clock = clock
        self.lock = asyncio.Lock()
        self.windows = {}
        self.budgets = {}
        self.holds = {}
        self.cache = {}
        self.available = True

    def check(self):
        if not self.available:
            raise ControlsUnavailable()

    async def _execute(self, command, *args, **kwargs):
        self.check()
        return await super()._execute(command, *args, **kwargs)

    async def rate_limit(self, key_id, limit, window_seconds):
        key_part(key_id)
        positive(limit)
        positive(window_seconds)
        async with self.lock:
            self.check()
            now = floor(self.clock())
            bucket = now // window_seconds
            key = (key_id, window_seconds, bucket)
            self.windows[key] = self.windows.get(key, 0) + 1
            if self.windows[key] > limit:
                raise RateLimited((bucket + 1) * window_seconds - now)

    async def reserve(self, key_id, amount, daily_limit, reservation_id=None):
        key_part(key_id)
        positive(amount)
        positive(daily_limit)
        async with self.lock:
            self.check()
            now = floor(self.clock())
            day = now // 86400
            bucket = (key_id, day)
            rid = key_part(reservation_id if reservation_id is not None else uuid4().hex)
            hold = (*bucket, rid)
            if hold in self.holds:
                raise ControlsUnavailable()
            used = self.budgets.get(bucket, 0)
            if used + amount > daily_limit:
                raise BudgetExceeded((day + 1) * 86400 - now)
            self.budgets[bucket] = used + amount
            self.holds[hold] = amount
            return Reservation(key_id, day, rid, amount)

    async def settle(self, reservation, actual):
        async with self.lock:
            self.check()
            bucket = (reservation.key_id, reservation.day)
            hold = (*bucket, reservation.reservation_id)
            if hold not in self.holds or floor(self.clock()) // 86400 > reservation.day + 1:
                raise ControlsUnavailable()
            reserved = self.holds[hold]
            if reserved is not None:
                if type(actual) is int and 0 <= actual <= 2**40:
                    self.budgets[bucket] += actual - reserved
                self.holds[hold] = None

    async def used(self, key_id):
        async with self.lock:
            return self.budgets.get((key_id, floor(self.clock()) // 86400), 0)

    async def consumption(self, key_ids, window_seconds):
        async with self.lock:
            self.check()
            now = floor(self.clock())
            return (sum(self.windows.get((k, window_seconds, now // window_seconds), 0) for k in key_ids),
                    sum(self.budgets.get((k, now // 86400), 0) for k in key_ids))

    async def cache_get(self, digest):
        async with self.lock:
            self.check()
            hit = self.cache.get(digest)
            if hit and hit[1] > self.clock():
                return hit[0]
            self.cache.pop(digest, None)

    async def cache_set(self, digest, data, ttl):
        positive(ttl)
        async with self.lock:
            self.check()
            self.cache[digest] = (data, self.clock()+ttl)


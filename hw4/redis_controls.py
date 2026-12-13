"""Atomic local Redis controls. All admission clocks come from Redis TIME."""
from dataclasses import dataclass
import re
from uuid import uuid4

from redis.asyncio import Redis
from redis.asyncio.retry import Retry
from redis.backoff import NoBackoff
from redis.exceptions import RedisError


class ControlsUnavailable(Exception):
    """Safe to report without including Redis connection or response details."""


class RateLimited(Exception):
    def __init__(self, retry_after):
        self.retry_after = int(retry_after)
        super().__init__('rate_limited')


class BudgetExceeded(Exception):
    def __init__(self, retry_after):
        self.retry_after = int(retry_after)
        super().__init__('daily_token_limit')


@dataclass(frozen=True)
class Reservation:
    key_id: str
    day: int
    reservation_id: str
    amount: int


# UTC fixed windows. The expiry is always the boundary of THIS bucket.
_RATE = """
local now = tonumber(redis.call('TIME')[1])
local window = tonumber(ARGV[1])
local bucket = math.floor(now / window)
local deadline = (bucket + 1) * window
local key = KEYS[1] .. ':' .. window .. ':' .. bucket
local count = redis.call('INCR', key)
redis.call('EXPIREAT', key, deadline)
return {count, deadline - now}
"""

# Each key has a hash per UTC day; "used" includes all outstanding holds.
# A settled field remains until the entire hash expires to deduplicate replays.
# Yesterday's hash stays one more day for calls spanning the midnight rollover.
_RESERVE = """
local now = tonumber(redis.call('TIME')[1])
local day = math.floor(now / 86400)
local reset = (day + 1) * 86400
local key = KEYS[1] .. ':' .. day
local amount = tonumber(ARGV[1])
local id = 'r:' .. ARGV[3]
if redis.call('HEXISTS', key, id) == 1 then
    return {-1, day, reset - now}
end
local used = tonumber(redis.call('HGET', key, 'used') or '0')
if used + amount > tonumber(ARGV[2]) then
    return {0, day, reset - now}
end
redis.call('HINCRBY', key, 'used', amount)
redis.call('HSET', key, id, ARGV[1])
redis.call('EXPIREAT', key, reset + 86400)
return {1, day, reset - now}
"""

_SETTLE = """
local id = 'r:' .. ARGV[1]
local hold = redis.call('HGET', KEYS[1], id)
if not hold then return -1 end
if hold == 'done' then return 0 end
if ARGV[2] ~= 'unknown' then
    local delta = tonumber(ARGV[2]) - tonumber(hold)
    redis.call('HINCRBY', KEYS[1], 'used', delta)
end
redis.call('HSET', KEYS[1], id, 'done')
return 1
"""


# One read-only snapshot of this deployment's configured keys at Redis time.
_CONSUMPTION = """
local now = tonumber(redis.call('TIME')[1])
local window = tonumber(ARGV[1])
local bucket = math.floor(now / window)
local day = math.floor(now / 86400)
local requests, tokens = 0, 0
for i = 1, #KEYS, 2 do
    requests = requests + tonumber(redis.call('GET', KEYS[i] .. ':' .. window .. ':' .. bucket) or '0')
    tokens = tokens + tonumber(redis.call('HGET', KEYS[i+1] .. ':' .. day, 'used') or '0')
end
return {requests, tokens}
"""


def key_part(value):
    if not isinstance(value, str) or not re.fullmatch(r'[A-Za-z0-9_.:-]{1,128}', value):
        raise ValueError('invalid control identifier')
    return value


def positive(value):
    # Stay inside Lua 5.1's exact integer range even when adding a reservation.
    if type(value) is not int or not 1 <= value <= 2**40:
        raise ValueError('invalid control limit')
    return value


class RedisControls:
    def __init__(self, client, prefix='hw4:v1'):
        self.client = client
        self.prefix = key_part(prefix)

    @classmethod
    def from_url(cls, url, *, prefix='hw4:v1'):
        # Never resubmit a timeout-ambiguous increment or reserve.
        client = Redis.from_url(url, decode_responses=False, socket_connect_timeout=1.5,
                                socket_timeout=2, max_connections=64,
                                retry=Retry(NoBackoff(), 0), retry_on_timeout=False)
        return cls(client, prefix)

    async def _execute(self, command, *args, **kwargs):
        try:
            return await command(*args, **kwargs)
        except (RedisError, OSError, TimeoutError):
            raise ControlsUnavailable() from None

    async def rate_limit(self, key_id, limit, window_seconds):
        limit = positive(limit)
        base = f'{self.prefix}:rate:{key_part(key_id)}'
        count, retry = await self._execute(self.client.eval, _RATE, 1, base, positive(window_seconds))
        if count > limit:
            raise RateLimited(retry)

    async def reserve(self, key_id, amount, daily_limit, reservation_id=None):
        base = f'{self.prefix}:tokens:{key_part(key_id)}'
        rid = key_part(reservation_id if reservation_id is not None else uuid4().hex)
        status, day, retry = await self._execute(self.client.eval, _RESERVE, 1, base,
                                                 positive(amount), positive(daily_limit), rid)
        if status == 0:
            raise BudgetExceeded(retry)
        if status != 1:
            # An ambiguous caller replay cannot authorize a second model call.
            raise ControlsUnavailable()
        return Reservation(key_id, day, rid, amount)

    async def consumption(self, key_ids, window_seconds):
        keys = [f'{self.prefix}:{bucket}:{key_part(key_id)}' for key_id in key_ids
                for bucket in ('rate', 'tokens')]
        requests, tokens = await self._execute(self.client.eval, _CONSUMPTION, len(keys), *keys,
                                                positive(window_seconds))
        return requests, tokens

    async def settle(self, reservation, actual):
        if actual is not None and (type(actual) is not int or not 0 <= actual <= 2**40):
            actual = None
        key = f'{self.prefix}:tokens:{key_part(reservation.key_id)}:{reservation.day}'
        status = await self._execute(self.client.eval, _SETTLE, 1, key, key_part(reservation.reservation_id),
                                     'unknown' if actual is None else actual)
        if status == -1:
            raise ControlsUnavailable()

    def cache_key(self, digest):
        if not isinstance(digest, str) or not re.fullmatch(r'[a-f0-9]{64}', digest):
            raise ValueError('invalid public cache digest')
        return f'{self.prefix}:public:{digest}'

    async def cache_get(self, digest):
        return await self._execute(self.client.get, self.cache_key(digest))

    async def cache_set(self, digest, data, ttl):
        await self._execute(self.client.set, self.cache_key(digest), data, ex=positive(ttl))

    async def close(self):
        await self.client.aclose()


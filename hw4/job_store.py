"""Atomic job lifecycle in the single-process HW4 Redis deployment."""
from dataclasses import dataclass, field
import json
import re
from uuid import uuid4

from hw4.redis_controls import ControlsUnavailable


class JobQueueFull(Exception):
    """Queue or total retained-job limit reached."""


@dataclass(frozen=True)
class ClaimedJob:
    job_id: str
    owner: str
    brief: str = field(repr=False)
    trace_id: str
    expires_at: int
    remaining_seconds: float
    queue_ms: int | None = None


# The FIFO, one running slot and bounded retention index share the existing
# controls namespace. Redis expires each record at its original UTC deadline.
_ENQUEUE = """
local time = redis.call('TIME')
local now = tonumber(time[1])
local expires = now + tonumber(ARGV[6])
redis.call('ZREMRANGEBYSCORE', KEYS[2], '-inf', now)
if redis.call('ZCARD', KEYS[2]) >= tonumber(ARGV[8]) then return 0 end
if redis.call('LLEN', KEYS[1]) >= tonumber(ARGV[7]) then
    -- Capacity can change across restarts; expired entries must not block a slot.
    for _, id in ipairs(redis.call('LRANGE', KEYS[1], 0, -1)) do
        if not redis.call('ZSCORE', KEYS[2], id) then redis.call('LREM', KEYS[1], 1, id) end
    end
    if redis.call('LLEN', KEYS[1]) >= tonumber(ARGV[7]) then return 0 end
end
local id = ARGV[2]
local key = ARGV[1] .. id
if redis.call('EXISTS', key) ~= 0 then return -1 end
redis.call('HSET', key, 'owner', ARGV[3], 'brief', ARGV[4], 'trace_id', ARGV[5],
           'status', 'queued', 'expires_at', expires, 'enqueued_ms', now * 1000 + math.floor(time[2] / 1000))
redis.call('EXPIREAT', key, expires)
redis.call('ZADD', KEYS[2], expires, id)
redis.call('RPUSH', KEYS[1], id)
-- A shorter configured TTL after a restart cannot delete an older live job's indexes.
local latest = redis.call('ZREVRANGE', KEYS[2], 0, 0, 'WITHSCORES')[2]
redis.call('EXPIREAT', KEYS[1], latest)
redis.call('EXPIREAT', KEYS[2], latest)
return 1
"""

_CLAIM = """
if redis.call('EXISTS', KEYS[2]) ~= 0 then return nil end
-- The FIFO's length is bounded at enqueue. Discard naturally expired entries.
for n = 1, redis.call('LLEN', KEYS[1]) do
    local id = redis.call('LPOP', KEYS[1])
    local key = ARGV[1] .. id
    if redis.call('HGET', key, 'status') == 'queued' then
        local data = redis.call('HMGET', key, 'owner', 'brief', 'trace_id', 'expires_at', 'enqueued_ms')
        redis.call('SET', KEYS[2], id, 'EXAT', data[4])
        redis.call('HSET', key, 'status', 'running')
        local time = redis.call('TIME')
        local remaining_ms = (tonumber(data[4]) - tonumber(time[1])) * 1000 - math.floor(tonumber(time[2]) / 1000)
        local elapsed = -1
        if data[5] then elapsed = tonumber(time[1])*1000 + math.floor(time[2]/1000) - tonumber(data[5]) end
        return {id, data[1], data[2], data[3], data[4], remaining_ms, elapsed}
    end
end
return nil
"""

_FINISH = """
if redis.call('GET', KEYS[2]) ~= ARGV[1] or redis.call('HGET', KEYS[1], 'status') ~= 'running' then
    return 0
end
if ARGV[2] == 'succeeded' then
    redis.call('HSET', KEYS[1], 'status', 'succeeded', 'result', ARGV[3])
else
    redis.call('HSET', KEYS[1], 'status', ARGV[2], 'reason', ARGV[3])
    redis.call('HDEL', KEYS[1], 'brief')
end
redis.call('DEL', KEYS[2])
return 1
"""

_INTERRUPT = """
local id = redis.call('GET', KEYS[1])
if not id then return 0 end
local key = ARGV[1] .. id
local interrupted = 0
if redis.call('HGET', key, 'status') == 'running' then
    redis.call('HSET', key, 'status', 'interrupted', 'reason', 'worker_interrupted')
    redis.call('HDEL', key, 'brief')
    interrupted = 1
end
redis.call('DEL', KEYS[1])
return interrupted
"""

_GET = """
if redis.call('HGET', KEYS[1], 'owner') ~= ARGV[1] then return nil end
return redis.call('HMGET', KEYS[1], 'status', 'trace_id', 'expires_at', 'reason', 'result', 'brief')
"""

_QUEUE_DEPTH = """
local queued = 0
for _, id in ipairs(redis.call('LRANGE', KEYS[1], 0, -1)) do
    if redis.call('HGET', ARGV[1] .. id, 'status') == 'queued' then queued = queued + 1 end
end
return queued
"""


class RedisJobStore:
    """Reuses RedisControls connections. The caller supplies a sanitized brief and validated result."""

    def __init__(self, controls, *, capacity=32, retained_capacity=256, ttl_seconds=3600):
        if (type(capacity) is not int or not 1 <= capacity <= 256
                or type(retained_capacity) is not int or not capacity <= retained_capacity <= 4096
                or type(ttl_seconds) is not int or not 1 <= ttl_seconds <= 86400):
            raise ValueError('invalid_job_capacity_or_retention')
        self.controls = controls
        self.capacity = capacity
        self.retained_capacity = retained_capacity
        self.ttl_seconds = ttl_seconds
        base = controls.prefix + ':jobs:'
        self.records = base + 'record:'
        self.queue = base + 'queue'
        self.running = base + 'running'
        self.retained = base + 'retained'

    async def _eval(self, script, keys, *args):
        return await self.controls._execute(self.controls.client.eval, script, len(keys), *keys, *args)

    async def enqueue(self, owner, brief, trace_id):
        if (not re.fullmatch(r'[a-f0-9]{64}', owner) or not re.fullmatch(r'[a-f0-9]{32}', trace_id)
                or not isinstance(brief, str) or not 0 < len(brief.encode('utf8')) <= 2048):
            raise ValueError('invalid_internal_job')
        job_id = uuid4().hex
        admitted = await self._eval(_ENQUEUE, (self.queue, self.retained),
                                    self.records, job_id, owner, brief, trace_id,
                                    self.ttl_seconds, self.capacity, self.retained_capacity)
        if admitted == 0:
            raise JobQueueFull()
        if admitted != 1:
            raise ControlsUnavailable()
        return job_id

    async def claim(self):
        data = await self._eval(_CLAIM, (self.queue, self.running), self.records)
        if data is None:
            return None
        job_id, owner, brief, trace_id, expires, remaining_ms, queue_ms = data
        return ClaimedJob(job_id.decode(), owner.decode(), brief.decode(), trace_id.decode(),
                          int(expires), max(0, remaining_ms) / 1000, queue_ms if queue_ms >= 0 else None)

    async def queue_depth(self):
        return await self._eval(_QUEUE_DEPTH, (self.queue,), self.records)

    async def get(self, owner, job_id):
        if not re.fullmatch(r'[a-f0-9]{32}', job_id):
            return None
        data = await self._eval(_GET, (self.records + job_id,), owner)
        if data is None:
            return None
        status, trace_id, expires, reason, result, brief = data
        if status is None or trace_id is None or expires is None:
            raise ValueError('invalid_stored_job')
        view = {'job_id': job_id, 'status': status.decode(), 'trace_id': trace_id.decode(),
                'expires_at': int(expires)}
        if reason is not None:
            view['reason'] = reason.decode()
        if status == b'succeeded':
            if result is None or len(result) > 65536 or brief is None:
                raise ValueError('invalid_stored_job')
            view['result'] = json.loads(result)
            view['brief'] = brief.decode()
        return view

    async def finish(self, job_id, *, status, reason=None, result=None):
        if not re.fullmatch(r'[a-f0-9]{32}', job_id):
            raise ValueError('invalid_job_id')
        if status == 'succeeded' and isinstance(result, dict) and reason is None:
            data = json.dumps(result, ensure_ascii=False, separators=(',', ':'), allow_nan=False)
            if len(data.encode('utf8')) > 65536:
                raise ValueError('job_result_too_large')
        elif (status in ('failed', 'interrupted') and result is None and isinstance(reason, str)
              and re.fullmatch(r'[a-z0-9_]{1,64}', reason)):
            data = reason
        else:
            raise ValueError('invalid_job_completion')
        return bool(await self._eval(_FINISH, (self.records + job_id, self.running), job_id, status, data))

    async def interrupt_running(self):
        """Startup or transport-ambiguity recovery, when no worker task is executing."""
        return await self._eval(_INTERRUPT, (self.running,), self.records)


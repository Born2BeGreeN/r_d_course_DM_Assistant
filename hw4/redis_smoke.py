"""Opt-in integration check against its own temporary local Compose Redis."""
import asyncio
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
from uuid import uuid4

from hw4.redis_controls import BudgetExceeded, RateLimited, RedisControls


async def verify(url):
    controls = RedisControls.from_url(url, prefix='hw4:compose-check')
    try:
        results = await asyncio.gather(*(controls.reserve('first', 10, 100) for _ in range(32)),
                                       return_exceptions=True)
        holds = [r for r in results if not isinstance(r, BaseException)]
        assert len(holds) == 10 and sum(isinstance(r, BudgetExceeded) for r in results) == 22
        different_key = await controls.reserve('second', 100, 100)
        await asyncio.gather(*(controls.settle(h, 3) for h in holds),
                             *(controls.settle(h, 3) for h in holds))
        fresh = await controls.reserve('first', 70, 100)
        await controls.settle(fresh, None)
        await controls.settle(fresh, 0)
        try:
            await controls.reserve('first', 1, 100)
        except BudgetExceeded:
            pass
        else:
            raise AssertionError('unknown usage did not retain the hold')
        assert await controls.client.hget(f'{controls.prefix}:tokens:second:{different_key.day}', 'used') == b'100'

        # Start near the beginning of a real Redis fixed window.
        window = 4
        sec, micro = await controls.client.time()
        await asyncio.sleep(window - (sec % window + micro / 1_000_000) + .05)
        sec, _ = await controls.client.time()
        key = f'{controls.prefix}:rate:rate-check:{window}:{sec // window}'
        deadline = (sec // window + 1) * window
        await controls.rate_limit('rate-check', 1, window)
        assert await controls.client.expiretime(key) == deadline
        await asyncio.sleep(1.05)
        before, _ = await controls.client.time()
        try:
            await controls.rate_limit('rate-check', 1, window)
        except RateLimited as error:
            after, _ = await controls.client.time()
            assert deadline - after <= error.retry_after <= deadline - before
        else:
            raise AssertionError('rate limit failed')
        assert await controls.client.expiretime(key) == deadline
        await controls.cache_set('a' * 64, b'checked', 1)
        assert await controls.cache_get('a' * 64) == b'checked'
        sec, micro = await controls.client.time()
        await asyncio.sleep(max(1.1, deadline - sec - micro/1_000_000 + .05))
        assert not await controls.client.exists(key)
        assert await controls.cache_get('a' * 64) is None
        await controls.rate_limit('rate-check', 1, window)
    finally:
        await controls.close()


def run_compose_check(check):
    """Run a check on a fresh loopback-only Compose project and remove its resources."""
    docker = shutil.which('docker')
    if docker is None:
        print('BLOCKED: Docker Compose CLI is unavailable.', file=sys.stderr)
        return 2
    if not __debug__:
        raise RuntimeError('Run the check with Python assertions enabled')
    for args in (['compose', 'version'], ['info', '--format', '{{.ServerVersion}}']):
        if subprocess.run([docker, *args], capture_output=True).returncode:
            print('BLOCKED: Docker Compose and a running local engine are required.', file=sys.stderr)
            return 2
    project = 'hw4-redis-check-' + uuid4().hex
    cmd = [docker, 'compose', '-p', project, '-f', str(Path(__file__).with_name('compose.redis.yml'))]
    env = dict(os.environ, HW4_REDIS_PORT='0')

    def compose(*args, capture_output=False):
        return subprocess.run([*cmd, *args], env=env, check=True, capture_output=capture_output, text=True)

    try:
        compose('up', '-d', '--wait', '--wait-timeout', '60', 'redis')
        address = compose('port', 'redis', '6379', capture_output=True).stdout.strip()
        if not re.fullmatch(r'127\.0\.0\.1:\d+', address):
            raise RuntimeError('Redis smoke instance must bind only to loopback')
        asyncio.run(check('redis://' + address + '/0'))
    finally:
        compose('down', '--volumes', '--timeout', '5')
    return 0


def main():
    exit_code = run_compose_check(verify)
    if exit_code:
        return exit_code
    print(json.dumps({'status': 'PASS', 'backend': 'Compose Redis', 'concurrent_reservations': 32,
                      'accepted': 10, 'independent_keys': 2, 'settlement_replay': 'PASS',
                      'rate_deadline_and_expiry': 'PASS', 'cache_expiry': 'PASS'}))
    return 0


if __name__ == '__main__':
    raise SystemExit(main())


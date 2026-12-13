"""Opt-in checks of the job store and HTTP restart on a private Compose Redis."""
import argparse
import asyncio
import json

from hw4.job_store import JobQueueFull, RedisJobStore
from hw4.redis_controls import RedisControls
from hw4.redis_smoke import run_compose_check


async def verify(url):
    owner, other = 'a' * 64, 'b' * 64
    brief = '{"source_ids":["dm_redwater_nell_vey","dm_witchlight_borrowed_echo_booth"]}'
    trace_id = '0' * 32
    first = RedisControls.from_url(url, prefix='hw4:jobs-check')
    try:
        store = RedisJobStore(first, capacity=4, retained_capacity=4, ttl_seconds=30)
        attempts = await asyncio.gather(*(store.enqueue(owner, brief, trace_id) for _ in range(12)),
                                        return_exceptions=True)
        ids = {job for job in attempts if isinstance(job, str)}
        assert len(ids) == 4 and sum(isinstance(exc, JobQueueFull) for exc in attempts) == 8
        claims = await asyncio.gather(*(store.claim() for _ in range(12)))
        running, = [job for job in claims if job is not None]
        assert running.job_id in ids and 0 < running.remaining_seconds <= 30
        assert (await store.get(owner, running.job_id))['status'] == 'running'
        waiting = ids - {running.job_id}
    finally:
        await first.close()

    # Reconstruct the job store on a new client; the same Redis is still running.
    second = RedisControls.from_url(url, prefix='hw4:jobs-check')
    try:
        store = RedisJobStore(second, capacity=4, retained_capacity=4, ttl_seconds=30)
        assert await store.interrupt_running() == 1
        assert await store.interrupt_running() == 0
        record = await store.get(owner, running.job_id)
        assert (record['status'], record['reason']) == ('interrupted', 'worker_interrupted')
        assert await store.get(other, running.job_id) is None
        assert await store.get(owner, 'f'*32) is None
        while waiting:
            job = await store.claim()
            assert job.job_id in waiting and job.brief == brief
            waiting.remove(job.job_id)
            assert await store.finish(job.job_id, status='failed', reason='insufficient_evidence')
            assert not await store.finish(job.job_id, status='interrupted', reason='worker_interrupted')
        assert await store.claim() is None
        try:
            await store.enqueue(owner, brief, trace_id)
        except JobQueueFull:
            pass  # Four retained terminal records still consume all four slots.
        else:
            raise AssertionError('terminal retention capacity exceeded')

        # Use a separate bounded namespace to exercise an actual short Redis TTL.
        expiry_controls = RedisControls(second.client, prefix='hw4:jobs-expiry-check')
        expiring = RedisJobStore(expiry_controls, capacity=1, retained_capacity=1, ttl_seconds=2)
        expiring_id = await expiring.enqueue(owner, brief, trace_id)
        await asyncio.sleep(2.1)
        assert await expiring.get(owner, expiring_id) is None
        assert await expiring.claim() is None
        assert not await second.client.exists(expiring.queue, expiring.running, expiring.retained)
        assert await expiring.enqueue(owner, brief, trace_id) != expiring_id
    finally:
        await second.close()


async def verify_http_restart(url):
    from hw4.tests.test_jobs_api import JobApiTests

    class ComposeRestartTest(JobApiTests):
        def fresh_controls(self):
            return RedisControls.from_url(url)

    scenario = ComposeRestartTest('test_restart_preserves_queue_interrupts_running_and_does_not_replay_model')
    # IsolatedAsyncioTestCase owns its own event loop, fixtures and cleanups.
    await asyncio.to_thread(scenario.debug)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--http-restart', action='store_true',
                        help='run two FastAPI lifespans with controlled model/retrieval and one real Redis')
    if parser.parse_args().http_restart:
        code = run_compose_check(verify_http_restart)
        if not code:
            print(json.dumps({'status': 'PASS', 'backend': 'Compose Redis', 'transport': 'in-process ASGI',
                              'app_lifespans': 2, 'accepted': 2, 'queue_full': 503,
                              'abandoned_status': 'interrupted', 'queued_status_after_restart': 'succeeded',
                              'validated_document_ids': 2, 'controlled_calls_by_lifespan': [1, 2],
                              'live_model_calls': 0}))
        return code
    code = run_compose_check(verify)
    if not code:
        print(json.dumps({'status':'PASS', 'backend':'Compose Redis', 'enqueue_attempts':12, 'admitted':4,
                          'concurrent_claims':12, 'claimed':1, 'queued_survived_reconnect':3,
                          'abandoned_interrupted':1, 'owner_isolation':'PASS', 'expiry':'PASS',
                          'retention_bound':'PASS', 'model_calls':0}))
    return code


if __name__ == '__main__':
    raise SystemExit(main())


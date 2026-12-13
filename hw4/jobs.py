"""Single-process, Redis-backed preparation jobs using the gateway's public agent."""
import asyncio
import hashlib
import time
from typing import get_args

from fastapi import Depends, HTTPException, Request, Response
from pydantic import ValidationError

from hw4.gateway import credential_for_key, limit_error
from hw4.audit import private_io, record
from hw4.privacy import redact_nested, instruction_like
from hw4.input_guard import guard_question
from hw4.http_contracts import AskRequest, ERROR_RESPONSES, ErrorResponse, request_trace
from hw4.job_contracts import JobAccepted, JobReason, JobRequest, JobStatus, PreparationBrief
from hw4.job_store import JobQueueFull
from hw4.model_budget import BudgetScope
from hw4.observability import emit_span, set_outcome
from hw4.redis_controls import BudgetExceeded, ControlsUnavailable
from hw4.service import CapacityError
from hw4.v1 import agent_turn


def job_owner(credential):
    # Rotation or reassignment of this key to another principal revokes access.
    identity = credential.key_id.encode() + b'\0' + credential.actor.principal.encode()
    return hashlib.sha256(b'hw4:job-owner:v1\0' + identity).hexdigest()


class JobWorker:
    def __init__(self, state, store):
        self.state = state
        self.store = store
        self.wake = asyncio.Event()
        self.ready = False
        self.task = None

    async def recover(self):
        # Called only when this process has no active job. A lost Redis reply
        # can leave a claim running even if the worker did not receive its ID.
        await self.store.interrupt_running()
        self.ready = True

    async def start(self):
        try:
            await self.recover()
        except ControlsUnavailable:
            pass  # Health remains available; job admission fails closed.
        # Lifespan creates this task outside an HTTP request. Cover claim, finish,
        # and Redis recovery as well as the model call itself.
        with private_io():
            self.task = asyncio.create_task(self.run(), name='hw4-preparation-worker')

    async def close(self):
        self.ready = False
        if self.task is not None:
            self.task.cancel()
            await asyncio.gather(self.task, return_exceptions=True)

    async def run(self):
        while True:
            self.wake.clear()
            try:
                if not self.ready:
                    await self.recover()
                claim_started = asyncio.get_running_loop().time()
                job = await self.store.claim()
                if job is not None:
                    obs = self.state.observability
                    with obs.bind(job.trace_id, 'job_worker'):
                        if job.queue_ms is not None:
                            emit_span('queue', 'ok', job.queue_ms)
                        started = time.perf_counter()
                        outcome = 'worker_interrupted'
                        obs.active('jobs', 1)
                        try:
                            outcome = await self.execute(job, deadline=claim_started + job.remaining_seconds)
                        except ControlsUnavailable:
                            outcome = 'controls_unavailable'
                            raise
                        finally:
                            obs.active('jobs', -1)
                            emit_span('job', outcome, (time.perf_counter()-started)*1000)
                    continue
            except ControlsUnavailable:
                self.ready = False
            try:
                await asyncio.wait_for(self.wake.wait(), timeout=1)
            except TimeoutError:
                pass

    async def execute(self, job, *, deadline):
        try:
            brief = PreparationBrief.model_validate_json(job.brief)
        except ValidationError:
            await self.store.finish(job.job_id, status='failed', reason='invalid_brief')
            return 'invalid_brief'

        settings = self.state.settings
        for key, actor in settings.api_keys.items():
            credential = credential_for_key(key, actor)
            if job_owner(credential) == job.owner:
                break
        else:
            await self.store.finish(job.job_id, status='failed', reason='owner_unavailable')
            return 'owner_unavailable'

        try:
            question = guard_question(brief.question(), settings.api_keys, job.trace_id, read_only=True)
            body = AskRequest(mode='public_lookup', question=question)
            budget = BudgetScope(self.store.controls, credential.key_id, settings.daily_tokens,
                                 settings.options.context)
            # Redis calculated the remaining TTL during the claim. Starting
            # the clock before that round trip also covers a delayed reply.
            if asyncio.get_running_loop().time() >= deadline:
                raise TimeoutError()
            async with asyncio.timeout_at(deadline):
                answer, signals = await agent_turn(self.state.sessions, budget, actor, body, job.trace_id,
                                                   settings.api_keys, lambda stage: None, final_evidence=False)
            if {'event': 'runtime_stop', 'reason': 'final'} not in signals:
                raise ValueError('runtime_stopped')
            started = time.perf_counter()
            evidence = 'output_rejected'
            try:
                result = brief.validate_result(answer, self.state.answer_cache.references, settings.api_keys, job.trace_id)
                evidence = 'validated'
            except ValueError as error:
                if error.args == ('insufficient_evidence',):
                    evidence = ('no_evidence' if answer.status == 'answer' or {'event': 'no_evidence'} in signals
                                else answer.status)
                raise
            finally:
                emit_span('output_guardrail', evidence, (time.perf_counter()-started)*1000)
        except BudgetExceeded:
            reason = 'daily_token_limit'
        except ControlsUnavailable:
            reason = 'controls_unavailable'
        except CapacityError:
            reason = 'capacity_exhausted'
        except TimeoutError:
            reason = 'runtime_deadline'
        except HTTPException as exc:
            reason = 'internal_error'
            if exc.detail in get_args(JobReason):
                reason = exc.detail
            elif exc.detail in ('untrusted_input', 'scope_denied'):
                reason = 'invalid_brief'
        except ValueError as exc:
            reason = exc.args[0] if exc.args in (('insufficient_evidence',), ('runtime_stopped',)) else 'output_rejected'
        except Exception:
            # Model and data-layer exception messages can contain private data.
            reason = 'internal_error'
        else:
            if await self.store.finish(job.job_id, status='succeeded', result=result.model_dump()):
                record(job.trace_id, 'job_completed')
                return 'succeeded'
            return 'worker_interrupted'
        # Cancellation propagates, leaving a claimed job for restart recovery.
        if await self.store.finish(job.job_id, status='failed', reason=reason):
            record(job.trace_id, 'job_failed')
        return reason


def install_job_routes(app, authenticate):
    @app.post('/jobs', status_code=202, response_model=JobAccepted, responses=ERROR_RESPONSES)
    async def enqueue(body: JobRequest, request: Request, response: Response, _=Depends(authenticate)):
        worker = request.app.state.jobs
        if not worker.ready or worker.task.done():
            raise HTTPException(503, 'controls_unavailable')
        fields = body.brief.model_dump()
        if (fields != redact_nested(fields, request.app.state.settings.api_keys)
                or any(instruction_like(doc) for doc in body.brief.source_ids)):
            raise HTTPException(422, 'invalid_request')
        payload = body.brief.model_dump_json()
        trace_id = request_trace(request)
        try:
            job_id = await worker.store.enqueue(job_owner(request.state.credential), payload, trace_id)
        except ControlsUnavailable as exc:
            raise limit_error(exc) from None
        except JobQueueFull:
            raise HTTPException(503, 'capacity_exhausted', headers={'Retry-After': '1'}) from None
        worker.wake.set()
        status_url = '/jobs/' + job_id
        response.headers['Location'] = status_url
        response.headers['Cache-Control'] = 'private, no-store'
        set_outcome('accepted')
        return JobAccepted(job_id=job_id, status_url=status_url, trace_id=trace_id)

    @app.get('/jobs/{job_id}', response_model=JobStatus, response_model_exclude_unset=True,
             responses={**ERROR_RESPONSES, 404: {'model': ErrorResponse}})
    async def inspect_job(job_id: str, request: Request, response: Response, _=Depends(authenticate)):
        state = request.app.state
        try:
            record = await state.jobs.store.get(job_owner(request.state.credential), job_id)
            if record is None:
                raise HTTPException(404, 'not_found')
            if record['status'] == 'succeeded':
                brief = PreparationBrief.model_validate_json(record.pop('brief'))
                record['result'] = brief.validate_result(record['result'], state.answer_cache.references,
                                                         state.settings.api_keys, record['trace_id'])
            status = JobStatus.model_validate(record)
        except ControlsUnavailable as exc:
            raise limit_error(exc) from None
        except (KeyError, TypeError, ValueError, RecursionError):
            raise HTTPException(502, 'output_rejected') from None
        response.headers['Cache-Control'] = 'private, no-store'
        return status

"""JSON and live SSE views of the same validated turn."""
import asyncio
from collections.abc import Awaitable
import json
import sqlite3
import time
from typing import get_args

from fastapi import Depends, HTTPException, Request, Response
from fastapi.responses import StreamingResponse
from pydantic import ValidationError

from starlette.background import BackgroundTask

from hw4.approvals import ApprovalError, ManualProposal, ProposalAccepted, approval_book
from hw4.http_contracts import (
    AskRequest, AskResponse, ERROR_RESPONSES, ErrorCode, ErrorResponse, StreamErrorResponse,
    request_trace, select_campaign,
)
from hw4.progress import observe_progress
from hw4.service import CapacityError
from hw4.audit import private_io, record
from hw4.input_guard import guard_question
from hw4.privacy import CREDENTIAL, redact_nested, redact_text
from hw4.retrieval_guard import RetrievedInstruction, instruction_in
from hw4.gateway import limit_error
from hw4.model_budget import budget_scope
from hw4.observability import emit_span, mark, set_outcome
from hw4.redis_controls import BudgetExceeded, ControlsUnavailable


PROGRESS_STAGES = frozenset(('model_started', 'first_model_content_token', 'model_finished'))


def safe_error(status, code, trace):
    if not isinstance(code, str) or code not in get_args(ErrorCode):
        code = 'internal_error'
        status = 500
    return ErrorResponse(error=code, http_status=status, trace_id=trace)


def scope_for(request, body, authenticated):
    if body.mode == 'public_lookup':
        return authenticated
    return campaign_scope(request, body, authenticated)


def campaign_scope(request, body, authenticated):
    principal = select_campaign(authenticated, body.campaign)
    if redact_text(body.session_id, request.app.state.settings.api_keys) != body.session_id:
        raise HTTPException(422, 'invalid_request')
    try:
        request.app.state.sessions.check_owner(principal, body.session_id)
    except PermissionError:
        raise HTTPException(403, 'scope_denied') from None
    return principal


def check_signals(signals):
    for signal in reversed(signals):
        if signal['event'] == 'provider_error':
            kind = signal['kind']
            retry = signal.get('retry_after')
            retry = (int(retry) if isinstance(retry, str) and retry.isascii() and retry.isdigit()
                     and 1 <= len(retry) <= 8 else None)
            if kind in ('provider_timeout', 'provider_5xx'):
                # The degraded response is final. No second inference or unvalidated answer.
                start = time.perf_counter()
                delay = 5 if retry is None else min(60, max(1, retry))
                failure = HTTPException(503, kind, headers={'Retry-After': str(delay)})
                emit_span('fallback', kind, (time.perf_counter() - start) * 1000)
                raise failure
            status = {'model_call_timeout': 504, 'provider_429': 429}.get(kind, 502)
            if kind == 'capacity_exhausted':
                raise HTTPException(503, kind, headers={'Retry-After': '1'})
            headers = {'Retry-After': str(retry)} if retry is not None else None
            raise HTTPException(status, kind, headers=headers)
    started = time.perf_counter()
    if any(s['event'] == 'credential_output_rejected' for s in signals):
        emit_span('output_guardrail', 'output_rejected', (time.perf_counter()-started)*1000)
        raise HTTPException(502, 'output_rejected')
    for signal in signals:
        if signal['event'] == 'runtime_stop':
            if signal['reason'] == 'run_deadline':
                raise HTTPException(504, 'runtime_deadline')
            if signal['reason'] == 'cost_budget':
                raise HTTPException(429, 'cost_budget')


def check_publishable(data, trace_id, api_keys, signals=(), *, final_evidence=True):
    start = time.perf_counter()
    outcome = 'output_rejected'
    try:
        result = AskResponse.model_validate(data)
        fields = result.model_dump()
        if redact_nested(fields, api_keys) != fields or instruction_in(fields) or CREDENTIAL in result.answer:
            raise HTTPException(502, 'output_rejected')
        if not final_evidence:
            outcome = 'ok'  # The preparation worker validates its two requested documents next.
        elif result.status == 'answer':
            outcome = 'validated' if result.sources else 'ok'
        elif result.status == 'abstain' and {'event': 'no_evidence'} in signals:
            outcome = 'no_evidence'
        else:
            outcome = result.status
        if final_evidence:
            set_outcome(result.status)
        return result
    except ValidationError:
        raise HTTPException(502, 'output_rejected') from None
    finally:
        emit_span('output_guardrail', outcome, (time.perf_counter() - start) * 1000)
        if outcome == 'output_rejected':
            record(trace_id, outcome)


async def publish_cache(request):
    pending = getattr(request.state, 'pending_cache', None)
    if pending:
        policy, digest, entry = pending
        if (policy is not request.app.state.answer_cache
                or not await policy.prompts_current(request.app.state.sessions.blocking)):
            return
        try:
            await request.state.controls.cache_set(digest, entry, request.app.state.settings.cache_ttl)
        except ControlsUnavailable:
            pass  # Optional write-through. The model call was already settled.


async def agent_turn(sessions, budget, principal, body, trace_id, api_keys, on_progress, *, final_evidence=True):
    """Run and validate one uncached turn for a trusted HTTP or worker scope."""
    try:
        with private_io(), budget_scope(budget), observe_progress(on_progress):
            safe, signals = await sessions.answer_v1(
                principal, body.session_id, body.question, public=body.mode == 'public_lookup')
    except RetrievedInstruction:
        record(trace_id, 'untrusted_retrieval')
        raise HTTPException(403, 'untrusted_retrieval') from None
    check_signals(signals)
    result = check_publishable({**safe, 'trace_id': trace_id}, trace_id, api_keys, signals,
                               final_evidence=final_evidence)
    record(trace_id, 'validated')
    return result, signals


async def validated_turn(request, body, principal, on_progress):
    policy = request.app.state.answer_cache
    keys = request.app.state.settings.api_keys
    try:
        question = guard_question(body.question, keys, request_trace(request), read_only=body.mode == 'public_lookup')
        eligible = body.mode == 'public_lookup' and question == body.question
        body = body.model_copy(update={'question': question})
        lookup_start = time.perf_counter()
        digest = policy.key_for(body, keys) if eligible else None
        if digest is not None and not await policy.prompts_current(request.app.state.sessions.blocking):
            digest = None
        if digest is not None:
            value = await request.state.controls.cache_get(digest)
            if value is not None:
                saved = policy.restore(value, body, request_trace(request), keys)
                if saved is not None:
                    checked = check_publishable(saved, request_trace(request), keys)
                    emit_span('cache', 'cache_hit', (time.perf_counter() - lookup_start)*1000)
                    return checked
        emit_span('cache', 'cache_bypass' if digest is None else 'cache_miss',
                  (time.perf_counter() - lookup_start)*1000)
        result, signals = await agent_turn(request.app.state.sessions, request.state.budget, principal,
                                          body, request_trace(request), keys, on_progress)
        if digest is not None:
            entry = policy.entry(result, body, signals, keys)
            if entry is not None:
                request.state.pending_cache = (policy, digest, entry)
        return result
    except (ControlsUnavailable, BudgetExceeded) as exc:
        raise limit_error(exc) from None
    except CapacityError:
        raise HTTPException(503, 'capacity_exhausted', headers={'Retry-After': '1'}) from None
    except PermissionError:
        raise HTTPException(403, 'scope_denied') from None
    except ValidationError:
        raise HTTPException(502, 'output_rejected') from None


async def until_disconnect(receive, work: Awaitable):
    """One ASGI receive consumer. Cancel and join work even on a quiet connection."""
    async def disconnected():
        while (await receive())['type'] != 'http.disconnect':
            pass

    task = asyncio.ensure_future(work)
    watcher = asyncio.create_task(disconnected())
    try:
        done, _ = await asyncio.wait((task, watcher), return_when=asyncio.FIRST_COMPLETED)
        if task in done:
            return await task
        raise HTTPException(499, 'request_cancelled')
    finally:
        for child in (task, watcher):
            if not child.done():
                child.cancel()
        await asyncio.gather(task, watcher, return_exceptions=True)


class LiveResponse(StreamingResponse):
    media_type = 'text/event-stream'

    async def __call__(self, scope, receive, send):
        # A receive watcher is necessary even on ASGI 2.4: a disconnected client
        # can be silent for the entire provider call before the next send.
        try:
            await until_disconnect(receive, self.stream_response(send))
        except HTTPException as exc:
            if exc.status_code != 499:
                raise
        except OSError:
            # A send can fail after the last receive check.
            pass
        else:
            if self.background:
                await self.background()
        finally:
            await self.body_iterator.aclose()


def event(name, data, *, comment=None):
    payload = json.dumps(data, ensure_ascii=False, allow_nan=False, separators=(',', ':'))
    prefix = f': {comment}\n' if comment else ''
    return f'{prefix}event: {name}\ndata: {payload}\n\n'


async def stream_turn(request, body, principal, start):
    trace = request_trace(request)
    queue = asyncio.Queue()
    elapsed = lambda: round((time.perf_counter()-start)*1000, 3)

    def progress(stage):
        # The bounded planner emits at most two events per call plus one TTFT event.
        if stage in PROGRESS_STAGES:
            queue.put_nowait(event('progress', {'stage': stage, 'elapsed_ms': elapsed(), 'trace_id': trace}))

    async def run():
        try:
            result = await validated_turn(request, body, principal, progress)
        except HTTPException as exc:
            retry = (exc.headers or {}).get('Retry-After')
            failure = safe_error(exc.status_code, exc.detail, trace)
            terminal = StreamErrorResponse(**failure.model_dump(),
                        retry_after_seconds=int(retry) if retry is not None else None).model_dump(exclude_none=True)
            set_outcome(failure.error)
        except asyncio.CancelledError:
            # Shutdown can cancel the model while the client is still connected.
            set_outcome('cancelled')
            queue.put_nowait(safe_error(499, 'request_cancelled', trace).model_dump())
            raise
        except Exception:
            set_outcome('internal_error')
            terminal = safe_error(500, 'internal_error', trace).model_dump()
        else:
            terminal = result
        queue.put_nowait(terminal)

    yield event('progress', {'stage': 'accepted', 'elapsed_ms': elapsed(), 'trace_id': trace})
    mark('first_event')
    work = asyncio.create_task(run())
    try:
        while True:
            item = await queue.get()
            if isinstance(item, str):
                yield item
            elif isinstance(item, AskResponse):
                yield event('result', item.model_dump(), comment=f'first_answer_text_ms={elapsed()}')
                mark('first_answer_text')
                return
            else:
                yield event('error', item)
                return
    finally:
        if not work.done():
            work.cancel()
        await asyncio.gather(work, return_exceptions=True)


def install_routes(app, authenticate):
    @app.post('/v1/notes/proposals', status_code=202, response_model=ProposalAccepted, responses=ERROR_RESPONSES)
    async def propose_note(body: ManualProposal, request: Request, authenticated=Depends(authenticate)):
        principal = campaign_scope(request, body, authenticated)
        trace = request_trace(request)
        keys = request.app.state.settings.api_keys
        payload = {'campaign': principal.campaign}
        for field in ('title', 'body'):
            payload[field] = guard_question(getattr(body, field), keys, trace, read_only=False,
                                            reject_credentials=True)

        sessions = request.app.state.sessions
        try:
            async with sessions.campaign_entry(principal, body.session_id, create=True) as entry:
                operation = approval_book(entry.runtime).propose(payload)
        except PermissionError:
            raise HTTPException(403, 'scope_denied') from None
        except ApprovalError as error:
            raise HTTPException(error.status, error.code) from None
        except CapacityError:
            raise HTTPException(503, 'capacity_exhausted') from None
        except (OSError, sqlite3.Error):
            raise HTTPException(503, 'notebook_unavailable') from None
        return ProposalAccepted(operation_id=operation, trace_id=trace)

    @app.post('/v1/ask', response_model=AskResponse, responses=ERROR_RESPONSES)
    async def ask(body: AskRequest, request: Request, response: Response, authenticated=Depends(authenticate)):
        principal = scope_for(request, body, authenticated)
        response.headers['Cache-Control'] = 'no-store'
        try:
            result = await until_disconnect(request.receive, validated_turn(request, body, principal, lambda _: None))
            await publish_cache(request)
            return result
        except HTTPException:
            raise
        except Exception:
            raise HTTPException(500, 'internal_error') from None

    @app.post('/v1/ask/stream', response_class=LiveResponse, responses={
        **ERROR_RESPONSES, 200: {'content': {'text/event-stream': {'schema': {'type': 'string'}}},
                                'description': 'Live progress followed by a validated result or typed error.'}})
    async def stream(body: AskRequest, request: Request, authenticated=Depends(authenticate)):
        principal = scope_for(request, body, authenticated)
        return LiveResponse(stream_turn(request, body, principal, time.perf_counter()),
                            background=BackgroundTask(publish_cache, request),
                            headers={'Cache-Control': 'no-store', 'X-Accel-Buffering': 'no'})


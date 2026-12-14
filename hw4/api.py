"""Authenticated HTTP entry points for the shared async runtime."""
import asyncio
from contextlib import AsyncExitStack, asynccontextmanager, suppress
from dataclasses import dataclass, field
import ipaddress
import json
import os
from pathlib import Path
import time
from urllib.parse import urlsplit

from fastapi import Depends, FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse
from fastapi.staticfiles import StaticFiles
import httpx
from pydantic import BaseModel, ConfigDict, Field, field_validator
from starlette.exceptions import HTTPException as StarletteHTTPException

from hw3.contracts import ROOT
from hw4.provider import AsyncOllama, OllamaModel, OllamaOptions
from hw4.service import BlockingPool, CapacityError, Principal, SearchOwner, Sessions, OwnedSearchAdventure
from hw4.approvals import install_approval_routes
from hw4.notebook import install_notebook_routes
from hw4.http_contracts import Grant, HealthResponse, request_trace, select_campaign
from hw4.answer_cache import PublicAnswerCache
from hw4.gateway import ProtectedRoute, actor, authenticate, get_controls, limit_error
from hw4.job_store import RedisJobStore
from hw4.jobs import JobWorker, install_job_routes
from hw4.model_budget import BudgetedModel, budget_scope
from hw4.redis_controls import BudgetExceeded, ControlsUnavailable, RedisControls
from hw4.v1 import check_signals, event, install_routes, safe_error
from hw4.observability import Observability, current_outcome, emit_span, set_outcome
from hw4.operations import install_metrics, route_name
from hw4.audit import http_status, metadata_logs, private_io, record
from hw4.input_guard import guard_question
from hw4.privacy import instruction_like, redact_nested, redact_text
from hw4.retrieval_guard import RetrievedInstruction
from hw4.public_output import _UNSAFE, project_answer
from starlette.datastructures import MutableHeaders


class UTF8JSONResponse(JSONResponse):
    # Windows PowerShell 5.1 otherwise decodes UTF-8 JSON as Latin-1.
    media_type = 'application/json; charset=utf-8'


@dataclass(frozen=True)
class Settings:
    api_keys: dict = field(repr=False)
    base_url: str = 'http://host.docker.internal:11434'
    options: OllamaOptions = field(default_factory=OllamaOptions)
    state_dir: Path = ROOT/'hw4/runtime'
    session_capacity: int = 64
    session_ttl: float = 900
    max_turns: int = 100
    search_capacity: int = 8
    redis_url: str = field(default='redis://127.0.0.1:6379/0', repr=False)
    request_limit: int = 60
    window_seconds: int = 60
    daily_tokens: int = 100_000
    cache_ttl: int = 300
    job_queue_capacity: int = 32
    job_retained_capacity: int = 256
    job_ttl_seconds: int = 3600
    public_final_format_hint: bool = False
    persist_notes: bool = False

    def __post_init__(self):
        if type(self.persist_notes) is not bool:
            raise ValueError('INVALID_PERSIST_NOTES')
        if type(self.public_final_format_hint) is not bool:
            raise ValueError('INVALID_PUBLIC_FINAL_FORMAT_HINT')
        url = urlsplit(self.base_url)
        local = url.hostname in ('localhost', 'host.docker.internal', 'ollama')
        try:
            local = local or ipaddress.ip_address(url.hostname).is_private
        except ValueError:
            pass
        if (url.scheme not in ('http', 'https') or not local or url.username or url.password
                or url.query or url.fragment or url.path not in ('', '/')):
            raise ValueError('LOCAL_OLLAMA_URL_REQUIRED')
        if not self.api_keys or any(not isinstance(k, str) or len(k) < 16
                                    or not isinstance(v, (Principal, Grant)) for k,v in self.api_keys.items()):
            raise ValueError('SERVER_API_KEYS_REQUIRED')
        if not (1 <= self.session_capacity <= 256 and 0 < self.session_ttl <= 3600
                and 1 <= self.max_turns <= 1000 and 1 <= self.search_capacity <= 64):
            raise ValueError('INVALID_CAPACITY')
        if (urlsplit(self.redis_url).scheme not in ('redis', 'rediss') or
                any(type(n) is not int or not 1 <= n <= maximum for n, maximum in (
                    (self.request_limit, 1_000_000), (self.window_seconds, 86400),
                    (self.daily_tokens, 1_000_000_000), (self.cache_ttl, 86400),
                    (self.job_queue_capacity, 256), (self.job_retained_capacity, 4096),
                    (self.job_ttl_seconds, 86400))) or self.job_retained_capacity < self.job_queue_capacity):
            raise ValueError('INVALID_REDIS_CONTROLS')

    @classmethod
    def from_env(cls):
        try:
            records = json.loads(os.environ['HW4_API_KEYS_JSON'])
            keys = {k: (Principal(**v) if 'campaign' in v else Grant(**v)) for k,v in records.items()}
            return cls(api_keys=keys, base_url=os.environ.get('HW4_OLLAMA_BASE_URL', 'http://host.docker.internal:11434'),
                       persist_notes={'0': False, '1': True}[os.environ.get('HW4_PERSIST_NOTES', '0')],
                       public_final_format_hint={'0': False, '1': True}[os.environ.get('HW4_PUBLIC_FINAL_FORMAT_HINT', '0')],
                       redis_url=os.environ.get('HW4_REDIS_URL', 'redis://127.0.0.1:6379/0'),
                       request_limit=int(os.environ.get('HW4_REQUEST_LIMIT', '60')),
                       window_seconds=int(os.environ.get('HW4_WINDOW_SECONDS', '60')),
                       daily_tokens=int(os.environ.get('HW4_DAILY_TOKENS', '100000')),
                       cache_ttl=int(os.environ.get('HW4_CACHE_TTL', '300')),
                       job_queue_capacity=int(os.environ.get('HW4_JOB_QUEUE_CAPACITY', '32')),
                       job_retained_capacity=int(os.environ.get('HW4_JOB_RETAINED_CAPACITY', '256')),
                       job_ttl_seconds=int(os.environ.get('HW4_JOB_TTL_SECONDS', '3600')),
                       options=OllamaOptions(model=os.environ.get('HW4_OLLAMA_MODEL', 'qwen3:4b'),
                                             context=int(os.environ.get('HW4_OLLAMA_CONTEXT', '4096'))))
        except (KeyError, ValueError, TypeError, AttributeError):
            raise ValueError('INVALID_HW4_SERVER_CONFIGURATION') from None


class ChatRequest(BaseModel):
    model_config = ConfigDict(extra='forbid', strict=True)
    question: str = Field(min_length=1, max_length=8000)
    session_id: str = Field(min_length=1, max_length=128, pattern=r'^[A-Za-z0-9_-]+$')

    @field_validator('question')
    @classmethod
    def byte_limit(cls, value):
        if len(value.encode('utf-8')) > 8000:
            raise ValueError('QUESTION_TOO_LARGE')
        return value


async def get_model(provider, settings):
    """Lifespan dependency shared by requests, streams and queued jobs."""
    identity = await provider.inspect(settings.options)
    return OllamaModel(provider, settings.options, identity)


def create_app(settings=None, *, client_factory=None, model_factory=None, search_factory=OwnedSearchAdventure,
               controls_factory=None, observability_factory=None):
    @asynccontextmanager
    async def lifespan(app):
        config = settings or Settings.from_env()
        app.state.settings = config
        config.state_dir.mkdir(parents=True, exist_ok=True)
        app.state.observability = (observability_factory or Observability)(config.state_dir)
        async with AsyncExitStack() as cleanup:
            cleanup.enter_context(metadata_logs())
            controls = app.state.controls_factory(config)
            cleanup.push_async_callback(controls.close)
            app.state.controls = controls
            # One provider pool for the entire lifespan.
            client = (client_factory(config) if client_factory else httpx.AsyncClient(
                base_url=config.base_url, trust_env=False, follow_redirects=False,
                limits=httpx.Limits(max_connections=32, max_keepalive_connections=16)))
            cleanup.push_async_callback(client.aclose)
            app.state.provider_client = client
            blocking = BlockingPool(workers=4, capacity=2*config.session_capacity+8)
            cleanup.push_async_callback(blocking.close)
            search = SearchOwner(search_factory, capacity=config.search_capacity, secrets=tuple(config.api_keys))
            cleanup.push_async_callback(search.close)
            provider = AsyncOllama(client, secrets=config.api_keys)
            if model_factory:
                model = model_factory(provider)
            else:
                # Jobs run outside FastAPI's request dependency solver. Resolve the
                # same application override once, before constructing the budget wrapper.
                provide_model = app.dependency_overrides.get(get_model, get_model)
                model = await provide_model(provider, config)
            await search.start()
            model = BudgetedModel(model, secrets=config.api_keys)
            app.state.answer_cache = await blocking.run(PublicAnswerCache.from_runtime, config, model, search.corpus)
            sessions = Sessions(model, search, blocking, config.state_dir, capacity=config.session_capacity,
                                ttl=config.session_ttl, max_turns=config.max_turns,
                                persist_notes=config.persist_notes,
                                public_final_format_hint=config.public_final_format_hint)
            cleanup.push_async_callback(sessions.close)
            app.state.sessions = sessions
            async def reap():
                while True:
                    await asyncio.sleep(min(config.session_ttl, 30))
                    await sessions.reap()
            reaper = asyncio.create_task(reap())

            async def stop_reaper():
                reaper.cancel()
                with suppress(asyncio.CancelledError):
                    await reaper

            cleanup.push_async_callback(stop_reaper)
            store = RedisJobStore(controls, capacity=config.job_queue_capacity,
                                  retained_capacity=config.job_retained_capacity, ttl_seconds=config.job_ttl_seconds)
            jobs = JobWorker(app.state, store)
            cleanup.push_async_callback(jobs.close)
            app.state.jobs = jobs
            await jobs.start()
            yield

    app = FastAPI(lifespan=lifespan, default_response_class=UTF8JSONResponse)
    app.add_middleware(PrivacyHTTPBoundary)
    app.state.controls_factory = controls_factory or (lambda config: RedisControls.from_url(config.redis_url))
    @app.get('/healthz', response_model=HealthResponse)
    async def healthz():
        return HealthResponse(status='ok')

    install_metrics(app)
    app.mount('/ui', StaticFiles(directory=Path(__file__).with_name('web'), html=True), name='ui')
    app.router.route_class = ProtectedRoute
    install_routes(app, actor)
    install_notebook_routes(app)
    install_approval_routes(app, actor, select_campaign)
    install_job_routes(app, actor)

    def uses_typed_errors(request):
        path = request.url.path
        return path == '/jobs' or path.startswith(('/v1/', '/jobs/'))

    @app.exception_handler(StarletteHTTPException)
    async def typed_http_error(request, error):
        if uses_typed_errors(request):
            if error.status_code == 400:
                error = HTTPException(422, 'invalid_request')
            elif error.status_code in (404, 405):
                error = HTTPException(error.status_code, 'not_found' if error.status_code == 404
                                      else 'method_not_allowed', headers=error.headers)
            failure = safe_error(error.status_code, error.detail, request_trace(request))
            set_outcome(failure.error)
            return UTF8JSONResponse(status_code=failure.http_status, content=failure.model_dump(),
                                    headers={'Cache-Control': 'no-store', **(error.headers or {})})
        set_outcome(error.detail)
        content = {'detail': error.detail}
        if request.url.path == '/chat':
            content['trace_id'] = request_trace(request)
        return UTF8JSONResponse(status_code=error.status_code, content=content, headers=error.headers)

    @app.exception_handler(RequestValidationError)
    async def invalid_request(request, error):
        # Pydantic defaults include raw input; do not reflect it to logs/clients.
        record(request_trace(request), 'validation_rejected')
        set_outcome('invalid_request')
        if uses_typed_errors(request):
            return await typed_http_error(request, HTTPException(422, 'invalid_request'))
        return UTF8JSONResponse(status_code=422, content={'detail': 'invalid_request'})

    @app.post('/chat')
    async def chat(body: ChatRequest, request: Request, principal: Principal = Depends(actor)):
        principal = select_campaign(principal)
        keys = app.state.settings.api_keys
        question = guard_question(body.question, keys, request_trace(request), read_only=True)
        if redact_text(body.session_id, keys) != body.session_id:
            raise HTTPException(422, 'invalid_request')
        with budget_scope(request.state.budget):
            work = asyncio.create_task(app.state.sessions.answer(principal, body.session_id, question))
        async def disconnected():
            while not await request.is_disconnected():
                await asyncio.sleep(.05)
        disconnect = asyncio.create_task(disconnected())
        try:
            done, _ = await asyncio.wait((work, disconnect), return_when=asyncio.FIRST_COMPLETED)
            if work not in done:
                work.cancel()
                with suppress(asyncio.CancelledError):
                    await work
                raise HTTPException(499, detail='request_cancelled')
            result, signals = await work
        except CapacityError:
            raise HTTPException(503, detail='capacity_exhausted', headers={'Retry-After': '1'}) from None
        except RetrievedInstruction:
            record(request_trace(request), 'untrusted_retrieval')
            raise HTTPException(403, 'untrusted_retrieval') from None
        except (ControlsUnavailable, BudgetExceeded) as exc:
            raise limit_error(exc) from None
        finally:
            disconnect.cancel()
            work.cancel()  # No effect on a completed task; propagates request cancellation.
            await asyncio.gather(work, disconnect, return_exceptions=True)
        check_signals([*signals, {'event': 'runtime_stop', 'reason': result['stop_reason']}])
        started = time.perf_counter()
        try:
            wire = legacy_output(result, question, principal, keys)
        except Exception:
            emit_span('output_guardrail', 'output_rejected', (time.perf_counter()-started)*1000)
            raise
        outcome = 'ok'
        if wire['status'] == 'answer' and wire['citations']:
            outcome = 'validated'
        elif wire['status'] == 'abstain' and {'event': 'no_evidence'} in signals:
            outcome = 'no_evidence'
        emit_span('output_guardrail', outcome, (time.perf_counter()-started)*1000)
        set_outcome(wire['status'])
        return wire

    def legacy_output(result, question, principal, keys):
        wire = {k: result[k] for k in ('status', 'answer', 'response_id', 'stop_reason')}
        # Keep the compatibility envelope while projecting evidence through the v1 checks.
        checked = project_answer(result, question, principal.campaign, public=False)
        if wire['status'] == 'answer':
            wire.update(answer=checked['answer'], status=checked['status'])
        wire['citations'] = [
            {**{k: row[k] for k in ('evidence_id', 'kind', 'document_id')},
             'locator': {k: v for k, v in row['locator'].items() if k in ('pages', 'sections', 'section', 'anchor')}}
            for row in result['citations'] if checked['sources']]
        if wire != redact_nested(wire, keys) or _UNSAFE.search(wire['answer']) or instruction_like(wire['answer']):
            raise HTTPException(502, 'output_rejected')
        return wire

    return app


class PrivacyHTTPBoundary:
    """Keep raw request validation and unexpected exceptions inside the HTTP boundary."""
    def __init__(self, app):
        self.app = app

    async def __call__(self, scope, receive, send):
        if scope['type'] != 'http':
            return await self.app(scope, receive, send)
        trace = request_trace(Request(scope))
        obs = scope['app'].state.observability
        with obs.bind(trace, route_name(scope['path'])):
            obs.active('requests', 1)
            try:
                await self.handle_http(scope, receive, send, trace)
            finally:
                obs.active('requests', -1)

    async def handle_http(self, scope, receive, send, trace):
        started = finished = streaming = False
        begin = time.perf_counter()
        end = None
        status = None

        async def traced_send(message):
            nonlocal started, finished, streaming, status, end
            if message['type'] == 'http.response.start':
                headers = MutableHeaders(scope=message)
                headers['X-Trace-ID'] = trace
                if scope['path'] == '/ui' or scope['path'].startswith('/ui/'):
                    headers['Content-Security-Policy'] = (
                        "default-src 'none'; script-src 'self'; style-src 'self'; img-src 'self'; "
                        "connect-src 'self'; base-uri 'none'; frame-ancestors 'none'; form-action 'none'")
                    headers['X-Content-Type-Options'] = 'nosniff'
                    headers['Referrer-Policy'] = 'no-referrer'
                    headers['Cache-Control'] = 'no-store'
                if scope['path'] in ('/v1/ui/context', '/v1/notes') or scope['path'].startswith('/v1/notes/'):
                    headers['Cache-Control'] = 'private, no-store'
                status = message['status']
                streaming = headers.get('content-type', '').startswith('text/event-stream')
                http_status(trace, message['status'])
                started = True
            await send(message)
            if message['type'] == 'http.response.body' and not message.get('more_body', False):
                finished = True
                end = time.perf_counter()

        with private_io():
            try:
                await self.app(scope, receive, traced_send)
            except Exception:
                # Export no exception message, HTTP body, validation input or traceback.
                record(trace, 'unexpected_error')
                set_outcome('internal_error')
                if not started:
                    response = UTF8JSONResponse(safe_error(500, 'internal_error', trace).model_dump(),
                                                status_code=500, headers={'Cache-Control': 'no-store'})
                    await response(scope, receive, traced_send)
                elif not finished:
                    body = event('error', safe_error(500, 'internal_error', trace).model_dump()) if streaming else ''
                    await traced_send({'type': 'http.response.body', 'body': body.encode('utf8')})
            finally:
                outcome = current_outcome('ok' if status is not None and status < 400 else 'failed')
                if not finished:
                    outcome = 'request_cancelled'
                elapsed_ms = ((end if end is not None else time.perf_counter()) - begin) * 1000
                emit_span('gateway', outcome, elapsed_ms, http_status=status)

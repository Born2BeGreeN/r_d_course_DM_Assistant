"""A disposable HW4 API served over real loopback TCP for a benchmark run."""
import asyncio
from contextlib import AsyncExitStack, asynccontextmanager, closing, contextmanager
from dataclasses import dataclass, field, replace
from functools import partial
import ipaddress
import json
import os
from pathlib import Path
import secrets
import socket
from tempfile import TemporaryDirectory
from threading import Lock
from urllib.parse import urlsplit
from uuid import uuid4

import httpx
import uvicorn
from starlette.requests import Request

from hw3.contracts import ROOT
from hw3.runtime_agent import DEFAULT_LIMITS
from hw4.api import Settings, create_app
from hw4.benchmark_client import REQUEST_ID_HEADER, load_workload, planned_requests
from hw4.benchmark_search import decode_measured_result
from hw4.http_contracts import Grant, request_trace
from hw4.observability import Observability, emit_span
from hw4.provider import OllamaOptions
from hw4.redis_controls import RedisControls
from hw4.service import OwnedSearchAdventure


class BenchmarkUnavailable(Exception):
    """Fixed operator-facing reason; no raw upstream exception or credential."""
    def __init__(self, reason):
        self.reason = reason
        super().__init__(reason)


@dataclass(frozen=True)
class Gateway:
    base_url: str
    api_key: str = field(repr=False)
    manifest: dict


def loopback_url(value, scheme):
    try:
        u = urlsplit(value)
        if u.hostname == 'localhost':
            host = '127.0.0.1'
        else:
            host = ipaddress.ip_address(u.hostname)
            if not host.is_loopback:
                raise ValueError
            host = f'[{host}]' if host.version == 6 else str(host)
        if (u.scheme != scheme or u.username is not None or u.password is not None or u.query or u.fragment
                or (scheme == 'http' and u.path not in ('', '/'))
                or (scheme == 'redis' and u.path not in ('', '/') and not u.path[1:].isdecimal())):
            raise ValueError
        return f'{scheme}://{host}:{u.port or (11434 if scheme == "http" else 6379)}' + (
            u.path if scheme == 'redis' else '')
    except (TypeError, ValueError):
        raise BenchmarkUnavailable('literal_loopback_endpoint_required') from None


class _SnapshotSearch(OwnedSearchAdventure):
    worker_module = 'hw4.benchmark_search'

    def __init__(self, snapshot):
        super().__init__()
        self.snapshot = snapshot

    def worker_environment(self, env):
        return super().worker_environment(env) | {'HW4_BENCH_QDRANT': str(self.snapshot)}

    def decode_worker_result(self, raw):
        return decode_measured_result(raw, emit_span)


class _Export(Observability):
    def __init__(self, state_dir, stream):
        super().__init__(state_dir)
        self.stream = stream
        self.export_lock = Lock()

    def _record(self, span):
        super()._record(span)
        with self.export_lock:
            self.stream.write(json.dumps(span, separators=(',', ':'), allow_nan=False) + '\n')
            self.stream.flush()


class _Server(uvicorn.Server):
    @contextmanager
    def capture_signals(self):
        # The invoking benchmark CLI owns cancellation and closes the lifespan.
        yield


class _ReceiptLinks:
    """Observe receipt at the private benchmark socket, even if the HTTP reply is lost."""

    def __init__(self, app, key, schedule, journal):
        self.app = app
        self.key = key.encode('ascii')
        self.journal = journal
        self.allowed = {r['request_id'].encode('ascii'):
                        ('/v1/ask/stream' if r['route'] == 'sse' else '/v1/ask') for r in schedule}
        self.counts = {}

    async def __call__(self, scope, receive, send):
        if scope['type'] == 'http' and scope['method'] == 'POST':
            headers = scope['headers']
            ids = [v for k, v in headers if k == REQUEST_ID_HEADER.encode('ascii')]
            keys = [v for k, v in headers if k == b'x-api-key']
            if (len(ids) == 1 and self.allowed.get(ids[0]) == scope['path']
                    and len(keys) == 1 and secrets.compare_digest(keys[0], self.key)):
                item = ids[0]
                # Preserve a second receipt as evidence of ambiguity. Bound rows to
                # twice the frozen schedule. The normal client dispatches each ID once.
                count = self.counts.get(item, 0)
                if count < 2:
                    trace = request_trace(Request(scope))
                    self.journal.write(json.dumps({'request_id': item.decode('ascii'), 'trace_id': trace},
                                                   separators=(',', ':')) + '\n')
                    self.journal.flush()
                    self.counts[item] = count + 1
        await self.app(scope, receive, send)


async def _prepare(snapshot):
    python = ROOT / ('hw2/.venv/Scripts/python.exe' if os.name == 'nt' else 'hw2/.venv/bin/python')
    if not python.is_file():
        raise BenchmarkUnavailable('hw2_interpreter_missing')
    env = OwnedSearchAdventure().worker_environment(os.environ)
    proc = await asyncio.create_subprocess_exec(str(python), '-s', '-m', 'hw4.benchmark_search',
                                               '--prepare', str(snapshot), cwd=ROOT,
                                               env=env | {'PYTHONNOUSERSITE':'1', 'PYTHONUTF8':'1'},
                                               stdout=asyncio.subprocess.PIPE, stderr=asyncio.subprocess.DEVNULL)
    try:
        stdout, _ = await asyncio.wait_for(proc.communicate(), timeout=90)
    except TimeoutError:
        raise BenchmarkUnavailable('hw2_snapshot_timeout') from None
    finally:
        if proc.returncode is None:
            proc.kill()
            await proc.wait()
    if proc.returncode:
        raise BenchmarkUnavailable('hw2_index_or_model_assets_unavailable')
    return json.loads(stdout)


async def _resident(base, model):
    async with httpx.AsyncClient(base_url=base, trust_env=False, follow_redirects=False, timeout=4) as client:
        try:
            info = await client.get('/api/ps')
            info.raise_for_status()
            models = info.json()['models']
            return any(r['name'] == model for r in models)
        except (httpx.HTTPError, ValueError, KeyError, TypeError):
            return None


@asynccontextmanager
async def local_gateway(run_dir, *, model='qwen3-hw4-instruct:4b', context=4096,
                        ollama_url='http://127.0.0.1:11434', redis_url='redis://127.0.0.1:6379/0',
                        paid=None, public_final_format_hint=False):
    """One fresh namespace, credential, Qdrant copy, state directory and export per invocation."""
    redis_url = loopback_url(redis_url, 'redis')
    ollama_url = loopback_url(ollama_url, 'http')
    run_dir = Path(run_dir)
    run_dir.mkdir(exist_ok=True, parents=True)
    prefix = 'hw4:benchmark:' + uuid4().hex
    key = secrets.token_urlsafe(32)
    async with AsyncExitStack() as stack:
        directory = Path(stack.enter_context(TemporaryDirectory(prefix='hw4-benchmark-')))
        stream = stack.enter_context((run_dir / 'spans.jsonl').open('x', encoding='utf8'))
        controls = RedisControls.from_url(redis_url, prefix=prefix)
        # Preflight only. The application's own controls pool is lifespan-owned.
        try:
            await controls._execute(controls.client.ping)
        except Exception:
            raise BenchmarkUnavailable('local_redis_unavailable') from None
        finally:
            await controls.close()
        snapshot = directory / 'qdrant'
        index = await _prepare(snapshot)
        # Retain production cache/agent/search limits. Only dedicated rate and daily
        # quotas are sized for the entire frozen workload including stress.
        settings = Settings({key: Grant('benchmark-public')}, base_url=ollama_url,
                            options=OllamaOptions(model=model, context=context), state_dir=directory/'state',
                            redis_url=redis_url, request_limit=1000, daily_tokens=10_000_000,
                            public_final_format_hint=public_final_format_hint)
        app = create_app(settings, search_factory=partial(_SnapshotSearch, snapshot),
                         controls_factory=lambda _: RedisControls.from_url(redis_url, prefix=prefix),
                         observability_factory=partial(_Export, stream=stream),
                         client_factory=paid.client_factory if paid is not None else None,
                         model_factory=paid.model_factory if paid is not None else None)
        try:
            await stack.enter_async_context(app.router.lifespan_context(app))
        except Exception:
            raise BenchmarkUnavailable('gateway_startup_failed_or_local_model_not_installed') from None
        cache = app.state.answer_cache
        if paid is not None:
            # FastAPI lifespan creates the common cache from local Settings.
            # The explicitly selected alternate adapter owns its transport and settings.
            cache = replace(cache, provider='https://api.openai.com/v1', generation=dict(paid.generation))
            app.state.answer_cache = cache
        if not cache.index_revision:
            raise BenchmarkUnavailable('cache_cannot_identify_frozen_index')
        manifest = {
            'provider': 'ollama' if paid is None else 'openai', 'model': app.state.sessions.model.identity,
            'generation': cache.generation, 'cache_provider': cache.provider,
            'public_final_format_hint': settings.public_final_format_hint,
            'cache_ttl_seconds': settings.cache_ttl, 'usage_adapter': index['usage_adapter'],
            'cache_policy_revision': cache.policy_revision, 'corpus_revision': cache.corpus_revision,
            'cache_index_revision': cache.index_revision, 'public_search': index,
            'prompt_sha256': {p.relative_to(ROOT).as_posix(): digest for p, digest in cache.prompt_files},
            'redis_namespace': prefix, 'session_capacity': settings.session_capacity,
            'search_capacity': settings.search_capacity, 'agent_limits': dict(DEFAULT_LIMITS),
            'request_limit': settings.request_limit, 'window_seconds': settings.window_seconds,
            'daily_tokens': settings.daily_tokens, 'cache_initial_entries': 0,
            'model_resident_before_first_request': await _resident(ollama_url, model) if paid is None else None,
        }
        sock = stack.enter_context(closing(socket.socket(socket.AF_INET, socket.SOCK_STREAM)))
        sock.bind(('127.0.0.1', 0))
        port = sock.getsockname()[1]
        schedule = planned_requests(load_workload(run_dir / 'workload.json'))
        journal = stack.enter_context((run_dir / 'receipt_links.jsonl').open('x', encoding='utf8'))
        observed = _ReceiptLinks(app, key, schedule, journal)
        server = _Server(uvicorn.Config(observed, lifespan='off', access_log=False, log_config=None,
                                        log_level='warning', proxy_headers=False))
        task = asyncio.create_task(server.serve(sockets=[sock]))
        try:
            async with asyncio.timeout(10):
                while not server.started:
                    if task.done():
                        raise BenchmarkUnavailable('loopback_http_startup_failed')
                    await asyncio.sleep(.02)
            yield Gateway(f'http://127.0.0.1:{port}', key, manifest)
        finally:
            server.should_exit = True
            await task

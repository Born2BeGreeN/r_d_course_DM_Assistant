"""Frozen, public-only HW4 client workload. Wall durations are monotonic at the caller."""
import asyncio
from contextlib import AsyncExitStack
import hashlib
from itertools import groupby
import json
from pathlib import Path
import re
import time
from urllib.parse import urlsplit

import httpx
from pydantic import ValidationError

from hw4.http_contracts import AskResponse, ErrorResponse, StreamErrorResponse


WORKLOAD_PATH = Path(__file__).resolve().parents[1] / 'evals/hw4/benchmark_workload.json'
REQUEST_ID_HEADER = 'x-hw4-benchmark-request'
_TRACE = re.compile(r'[0-9a-f]{32}\Z')
_ENDPOINT = {'json': '/v1/ask', 'sse': '/v1/ask/stream'}
_TIMEOUTS = {'client_timeout', 'model_call_timeout', 'runtime_deadline', 'provider_timeout'}
_MAX_BODY = 256 * 1024


def load_workload(path=WORKLOAD_PATH):
    config = json.loads(Path(path).read_bytes())
    rows = config['questions']
    ids = {row['id'] for row in rows}
    if (len(rows) < 20 or len(ids) != len(rows) or len({r['question'] for r in rows}) != len(rows)
            or config['cold_query_id'] not in ids or type(config['seed']) is not int
            or not 3 <= config['warm_rounds'] <= 20 or not 1 <= config['warm_concurrency'] <= 20
            or config['stress_clients'] != 20 or any(
                not re.fullmatch('q[0-9]{2,3}', row['id']) or row['route'] not in _ENDPOINT
                or not 0 < len(row['question'].strip()) <= 2000 for row in rows)):
        raise ValueError('invalid_frozen_benchmark_workload')
    return config


def planned_requests(workload):
    """Materialize the full dispatch schedule before I/O, independent of completion order."""
    rows = workload['questions']
    by_id = {row['id']: row for row in rows}
    plan = []

    def append(phase, number, selected, width):
        for index, row in enumerate(selected):
            plan.append({'request_id': f"{phase}-{number:02}-{row['id']}", 'query_id': row['id'],
                         'route': row['route'], 'phase': phase, 'round': number,
                         'wave': index // width, 'client': index % width})

    def seeded(phase, number):
        def key(row):
            label = f"{workload['seed']}|{phase}|{number}|{row['id']}"
            return hashlib.sha256(label.encode('ascii')).digest()
        return sorted(rows, key=key)

    append('cold', 0, [by_id[workload['cold_query_id']]], 1)
    for number in range(1, workload['warm_rounds'] + 1):
        append('warm', number, seeded('warm', number), workload['warm_concurrency'])
    width = workload['stress_clients']
    append('stress', 0, seeded('stress', 0)[:width], width)
    return plan


async def _json_body(response):
    raw = bytearray()
    async for chunk in response.aiter_bytes():
        if len(raw) + len(chunk) > _MAX_BODY:
            raise ValueError('oversized_benchmark_response')
        raw.extend(chunk)
    return bytes(raw)


async def _sse_events(response):
    """Dispatch on blank lines, retaining multiline data but dropping heartbeats and comments."""
    event, data, size = 'message', [], 0
    async for line in response.aiter_lines():
        size += len(line) + 1
        if size > _MAX_BODY:
            raise ValueError('oversized_benchmark_stream')
        if not line:
            if data:
                yield event, '\n'.join(data)
            event, data = 'message', []
            continue
        name, _, value = line.partition(':')
        value = value.removeprefix(' ')
        if name == 'event':
            event = value
        elif name == 'data':
            data.append(value)
    if data:
        raise ValueError('truncated_event')


def _trace(row, value):
    if not isinstance(value, str) or not _TRACE.fullmatch(value):
        raise ValueError('invalid_server_trace_id')
    if row['trace_id'] is not None and value != row['trace_id']:
        raise ValueError('mismatched_trace')
    row['trace_id'] = value


def _result(row, data, arrived_ms):
    answer = AskResponse.model_validate_json(data)
    _trace(row, answer.trace_id)
    row.update(status=answer.status, source_count=len(answer.sources), terminal='result',
               terminal_http_status=row['http_status'])
    # The benchmark sends its frozen public questions only. Keep parity evidence without answer text.
    row['answer_sha256'] = hashlib.sha256(answer.answer.encode('utf-8')).hexdigest()
    references = sorted(json.dumps(ref.model_dump(), ensure_ascii=False, sort_keys=True,
                                   separators=(',', ':')) for ref in answer.sources)
    row['sources_sha256'] = hashlib.sha256(json.dumps(references, ensure_ascii=False).encode('utf-8')).hexdigest()
    if row['route'] == 'sse' and answer.answer.strip():
        row['ttft_ms'] = arrived_ms


def _error(row, data, *, stream=False):
    schema = StreamErrorResponse if stream else ErrorResponse
    error = schema.model_validate_json(data)
    _trace(row, error.trace_id)
    row.update(error=error.error, terminal='error', terminal_http_status=error.http_status)


async def _read_stream(response, row, elapsed):
    async for name, data in _sse_events(response):
        arrived = elapsed()
        if row['first_event_ms'] is None:
            row['first_event_ms'] = arrived
        if row['terminal'] != 'incomplete':
            raise ValueError('event_after_terminal')
        if name == 'progress':
            progress = json.loads(data)
            if not isinstance(progress, dict):
                raise ValueError('malformed_progress')
            _trace(row, progress.get('trace_id'))
            if progress.get('stage') == 'first_model_content_token' and row['provider_content_event_ms'] is None:
                row['provider_content_event_ms'] = arrived
        elif name == 'result':
            _result(row, data, arrived)
        elif name == 'error':
            _error(row, data, stream=True)
        else:
            raise ValueError('unexpected_event')
        if row['terminal'] != 'incomplete':
            row['terminal_ms'] = arrived
    if row['terminal'] == 'incomplete':
        raise ValueError('missing_terminal')


async def measure_request(client, item, question, timeout_seconds=180, *, clock=time.perf_counter):
    row = {**item, 'trace_id': None, 'status': 'error', 'error': None, 'http_status': None,
           'terminal_http_status': None, 'ttft_ms': None, 'e2e_ms': None, 'terminal_ms': None,
           'first_event_ms': None, 'provider_content_event_ms': None, 'client_attempts': 1,
           'timed_out': False, 'terminal': 'incomplete', 'source_count': None}
    route = item['route']
    start = clock()

    def elapsed():
        return round((clock() - start) * 1000, 3)

    try:
        # A wall deadline bounds the entire request, including streams sending keepalives.
        async with asyncio.timeout(timeout_seconds):
            async with client.stream('POST', _ENDPOINT[route], headers={REQUEST_ID_HEADER: item['request_id']},
                                     json={'question': question, 'mode': 'public_lookup'}) as response:
                row['http_status'] = response.status_code
                if 'x-trace-id' in response.headers:
                    _trace(row, response.headers['x-trace-id'])
                media = response.headers.get('content-type', '').partition(';')[0].strip().lower()
                if response.status_code != 200:
                    raw = await _json_body(response)
                    row['terminal_ms'] = elapsed()
                    if media == 'application/json':
                        try:
                            _error(row, raw)
                        except ValidationError:
                            row.update(error='http_error', terminal='error', terminal_http_status=response.status_code)
                    else:
                        row.update(error='http_error', terminal='error', terminal_http_status=response.status_code)
                elif route == 'sse' and media == 'text/event-stream':
                    await _read_stream(response, row, elapsed)
                elif route == 'json' and media == 'application/json':
                    raw = await _json_body(response)
                    row['terminal_ms'] = elapsed()
                    _result(row, raw, row['terminal_ms'])
                else:
                    raise ValueError('unexpected_response_type')
                row['e2e_ms'] = elapsed() if route == 'sse' else row['terminal_ms']
    except (TimeoutError, httpx.TimeoutException):
        row['error'] = 'client_timeout'
    except httpx.RequestError:
        row['error'] = 'client_transport'
    except (ValueError, UnicodeError, RecursionError):
        row['error'] = 'client_protocol'
    if row['error'] in {'client_timeout', 'client_transport', 'client_protocol'}:
        row.update(ttft_ms=None, e2e_ms=elapsed(), status='error', terminal='incomplete', source_count=None)
    row['timed_out'] = row['error'] in _TIMEOUTS
    return row


async def run_workload(base_url, api_key, *, workload=None, on_record=None, timeout_seconds=180, stress_keys=None):
    """No client retries. Report each completion before advancing to the next fixed wave."""
    address = urlsplit(base_url)
    if (address.hostname not in ('127.0.0.1', 'localhost', '::1') or address.scheme != 'http'
            or address.username or address.password or address.query or address.fragment
            or address.path not in ('', '/')):
        raise ValueError('loopback_benchmark_gateway_required')
    workload = load_workload() if workload is None else workload
    plan = planned_requests(workload)
    questions = {row['id']: row['question'] for row in workload['questions']}
    keys = [api_key] * workload['stress_clients'] if stress_keys is None else list(stress_keys)
    if len(keys) != workload['stress_clients']:
        raise ValueError('one_key_per_stress_client_required')
    rows = []

    def new_client(key):
        return httpx.AsyncClient(base_url=base_url, headers={'X-API-Key': key}, timeout=None,
                                 trust_env=False, follow_redirects=False,
                                 limits=httpx.Limits(max_connections=1, max_keepalive_connections=1))

    async def wave(group, clients):
        barrier = asyncio.Barrier(len(group))
        async def send(item):
            await barrier.wait()
            row = await measure_request(clients[item['client']], item, questions[item['query_id']], timeout_seconds)
            rows.append(row)
            if on_record is not None:
                on_record(row)
        async with asyncio.TaskGroup() as tasks:
            for item in group:
                tasks.create_task(send(item))

    async with AsyncExitStack() as stack:
        warm = [await stack.enter_async_context(new_client(api_key)) for _ in range(workload['warm_concurrency'])]
        for identity, group in groupby(plan, key=lambda row: (row['phase'], row['round'], row['wave'])):
            if identity[0] == 'stress':
                clients = [await stack.enter_async_context(new_client(key)) for key in keys]
            else:
                clients = warm
            await wave(list(group), clients)
    return rows

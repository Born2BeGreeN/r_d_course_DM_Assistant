"""Native asynchronous Ollama transport. No sync adapter, thread or subprocess."""
import asyncio
from copy import deepcopy
from dataclasses import dataclass
import json
import math
import re
import time

import httpx

from hw3.contracts import ROOT
from hw3.model import ModelError
from hw4.privacy import CREDENTIAL, redact_nested, redact_text
from hw4.progress import current_progress


class ProviderError(ModelError):
    kind = 'provider_transport'

    def __init__(self, *, elapsed_s, status=None, retry_after=None):
        super().__init__(self.kind)  # Never export HTTP body, URL or prompt.
        self.signal = {'kind': self.kind, 'elapsed_s': elapsed_s,
                       'status': status, 'retry_after': retry_after,
                       'input_tokens': None, 'output_tokens': None}


class ProviderTimeout(ProviderError, TimeoutError):
    kind = 'provider_timeout'


class ModelCallDeadline(ProviderError, TimeoutError):
    kind = 'model_call_timeout'


class ProviderPoolTimeout(ProviderError, TimeoutError):
    kind = 'capacity_exhausted'


class ProviderCancelled(asyncio.CancelledError):
    """Carry only measurements already received while unwinding a live request."""

    def __init__(self, status, usage):
        super().__init__()
        self.status = status
        self.usage = usage


class ProviderRateLimit(ProviderError):
    kind = 'provider_429'


class ProviderServerError(ProviderError):
    kind = 'provider_5xx'


class ProviderProtocolError(ProviderError):
    kind = 'provider_protocol'


def public_provider_error(error, elapsed):
    """Only trusted types and numeric measurements can enter the runtime trace."""
    status = None
    signal = {}
    if type(error) in (ProviderError, ProviderTimeout, ModelCallDeadline, ProviderPoolTimeout,
                       ProviderRateLimit, ProviderServerError, ProviderProtocolError):
        error_type = type(error)
        signal = error.signal if isinstance(error.signal, dict) else {}
        status = signal.get('status')
        if error_type is ProviderServerError and (type(status) is not int or not 500 <= status <= 599):
            error_type = ProviderError
        if error_type is ProviderRateLimit and status != 429:
            error_type = ProviderError
    else:
        error_type = ProviderTimeout if isinstance(error, (TimeoutError, httpx.TimeoutException)) else ProviderError
        if isinstance(error, httpx.PoolTimeout):
            error_type = ProviderPoolTimeout
        # HW3's OpenAI adapter wraps urllib.HTTPError in an exact, fixed code.
        # Subprocess failures and arbitrary exception strings carry no HTTP status.
        if type(error) is ModelError and len(error.args) == 1 and isinstance(error.args[0], str):
            match = re.fullmatch(r'openai_http_([1-5][0-9]{2})', error.args[0])
            if match:
                status = int(match[1])
                if status == 429:
                    error_type = ProviderRateLimit
                elif status >= 500:
                    error_type = ProviderServerError
    retry = signal.get('retry_after')
    result = error_type(elapsed_s=elapsed,
                        status=status if type(status) is int and 100 <= status <= 599 else None,
                        retry_after=retry if isinstance(retry, str) and re.fullmatch(r'[0-9]{1,8}', retry) else None)
    for key in ('input_tokens', 'output_tokens'):
        count = signal.get(key)
        if type(count) is int and 0 <= count <= 2**40:
            result.signal[key] = count
    return result


def checked_response(raw, secrets, elapsed):
    """Retain native message data, usage, finish reasons and timing on the HW4 path."""
    if not isinstance(raw, dict):
        raise ProviderProtocolError(elapsed_s=elapsed)
    safe = {}
    if 'message' in raw:
        safe['message'] = redact_nested(raw['message'], secrets)
        if safe['message'] != raw['message']:
            safe['_privacy_masked'] = True
            if CREDENTIAL in json.dumps(safe['message'], ensure_ascii=False):
                safe['_credential_removed'] = True
    if type(raw.get('done')) is bool:
        safe['done'] = raw['done']
    if 'done_reason' in raw:
        # Provider text in a finish-reason slot is not trusted telemetry.
        reason = raw['done_reason']
        safe['done_reason'] = reason if reason in ('stop', 'length', 'load', 'unload',
                                                   'tool_calls', 'content_filter') else 'unknown'
    for key in ('prompt_eval_count', 'eval_count', 'total_duration', 'load_duration',
                'prompt_eval_duration', 'eval_duration'):
        n = raw.get(key)
        if type(n) is int and 0 <= n <= 2**63-1:
            safe[key] = n
    transport = raw.get('_transport')
    if isinstance(transport, dict):
        safe['_transport'] = {}
        for key in ('elapsed_s', 'first_content_s', 'status'):
            value = transport.get(key)
            if type(value) in (int, float) and 0 <= value <= 2**63-1 and math.isfinite(value):
                safe['_transport'][key] = value
    return safe


@dataclass(frozen=True)
class OllamaOptions:
    model: str = 'qwen3:4b'
    context: int = 4096
    think: bool = False

    def __post_init__(self):
        if (not re.fullmatch(r'[A-Za-z0-9_.:/-]{1,128}', self.model)
                or 'cloud' in self.model.lower() or self.context not in (4096, 8192)):
            raise ValueError('INVALID_LOCAL_MODEL_OPTIONS')


MAX_RESPONSE_BYTES = 4 * 1024 * 1024


async def _frames(response, elapsed):
    """Decode bounded NDJSON as complete records arrive, including split UTF-8."""
    size = 0
    partial = bytearray()
    async for chunk in response.aiter_bytes():
        size += len(chunk)
        if size > MAX_RESPONSE_BYTES:
            raise ProviderProtocolError(elapsed_s=elapsed())
        *lines, rest = chunk.split(b'\n')
        for line in lines:
            partial.extend(line)
            if partial.strip():
                yield json.loads(partial)
            partial.clear()
        partial.extend(rest)
    if partial.strip():
        yield json.loads(partial)


async def _chat_stream(response, elapsed, progress, usage):
    content, thinking, calls = [], [], []
    terminal = None
    first_content_s = None
    async for frame in _frames(response, elapsed):
        if (terminal is not None or not isinstance(frame, dict) or 'error' in frame
                or type(frame.get('done')) is not bool):
            raise ProviderProtocolError(elapsed_s=elapsed())
        message = frame.get('message')
        if not isinstance(message, dict) or message.get('role') != 'assistant':
            raise ProviderProtocolError(elapsed_s=elapsed())
        text = message.get('content', '')
        thought = message.get('thinking', '')
        tools = message.get('tool_calls', [])
        if (not isinstance(text, str) or not isinstance(thought, str)
                or not isinstance(tools, list) or not all(isinstance(t, dict) for t in tools)):
            raise ProviderProtocolError(elapsed_s=elapsed())
        if text:
            if first_content_s is None:
                first_content_s = elapsed()
                progress.first_content()
            content.append(text)
        if thought:
            thinking.append(thought)
        calls.extend(tools)
        if frame['done']:
            terminal = frame
            for source, target in (('prompt_eval_count', 'input_tokens'), ('eval_count', 'output_tokens')):
                count = terminal.get(source)
                if type(count) is int and 0 <= count <= 2**40:
                    usage[target] = count
    if terminal is None:
        raise ProviderProtocolError(elapsed_s=elapsed())
    message = {'role': 'assistant', 'content': ''.join(content)}
    if thinking:
        message['thinking'] = ''.join(thinking)
    if calls:
        message['tool_calls'] = calls
    terminal['message'] = message
    terminal['_transport'] = {'elapsed_s': elapsed(), 'status': 200,
                              'first_content_s': first_content_s}
    return terminal


class AsyncOllama:
    def __init__(self, client, *, secrets=()):
        self.client = client
        suffix = (ROOT/'prompts/hw3/qwen3_nothink_v1.txt').read_text(encoding='utf-8').strip()
        self.nothink = redact_text(suffix, secrets)

    async def inspect(self, options):
        raw = await self.request('GET', '/api/tags', None, 10)
        models = raw.get('models')
        if not isinstance(models, list):
            raise ProviderProtocolError(elapsed_s=raw['_transport']['elapsed_s'])
        model = next((m for m in models if isinstance(m, dict) and m.get('name') == options.model), None)
        if (not model or model.get('remote_model') or model.get('remote_host')
                or type(model.get('size')) is not int or model['size'] < 1000000
                or not isinstance(model.get('digest'), str) or not re.fullmatch('[a-f0-9]{64}', model['digest'])):
            raise ModelError('local_model_not_installed_or_remote')
        return {'tag': options.model, 'digest': model['digest']}

    async def request(self, method, path, body, timeout, *, progress=None):
        start = time.perf_counter()
        elapsed = lambda: round(time.perf_counter()-start, 6)
        observed_status = None
        usage = {}
        timer = asyncio.timeout(timeout)
        try:
            async with timer:
                async with self.client.stream(method, path, json=body, timeout=timeout) as response:
                    observed_status = response.status_code
                    retry = response.headers.get('retry-after', '')
                    retry = retry if retry.isascii() and retry.isdigit() and len(retry) <= 8 else None
                    if response.status_code == 429:
                        raise ProviderRateLimit(elapsed_s=elapsed(), status=429, retry_after=retry)
                    if 500 <= response.status_code <= 599:
                        raise ProviderServerError(elapsed_s=elapsed(), status=response.status_code, retry_after=retry)
                    if response.status_code != 200:
                        raise ProviderError(elapsed_s=elapsed(), status=response.status_code)
                    if progress is not None:
                        return await _chat_stream(response, elapsed, progress, usage)
                    data = bytearray()
                    async for chunk in response.aiter_bytes():
                        data.extend(chunk)
                        if len(data) > MAX_RESPONSE_BYTES:
                            raise ProviderProtocolError(elapsed_s=elapsed())
                    raw = json.loads(data)
                    if not isinstance(raw, dict) or 'error' in raw:
                        raise ProviderProtocolError(elapsed_s=elapsed())
                    raw['_transport'] = {'elapsed_s': elapsed(), 'status': 200}
                    return raw
        except ProviderError as error:
            error.signal['status'] = observed_status
            error.signal.update(usage)
            raise
        except asyncio.CancelledError:
            raise ProviderCancelled(observed_status, usage) from None
        except httpx.PoolTimeout:
            failure = ProviderPoolTimeout(elapsed_s=elapsed())
        except TimeoutError:
            error_type = ModelCallDeadline if timer.expired() else ProviderTimeout
            failure = error_type(elapsed_s=elapsed(), status=observed_status)
        except httpx.TimeoutException:
            failure = ProviderTimeout(elapsed_s=elapsed(), status=observed_status)
        except httpx.RequestError:
            failure = ProviderError(elapsed_s=elapsed(), status=observed_status)
        except (ValueError, RecursionError):
            failure = ProviderProtocolError(elapsed_s=elapsed(), status=observed_status)
        failure.signal.update(usage)
        raise failure

    async def chat(self, call, options):
        messages = deepcopy(call.messages)
        prefix = 0
        while prefix < len(messages) and messages[prefix].get('role') == 'system':
            prefix += 1
        if prefix > 1:
            messages = [{'role': 'system', 'content': '\n\n'.join(m['content'] for m in messages[:prefix])},
                        *messages[prefix:]]
        if not options.think and options.model.startswith('qwen3'):
            if messages and messages[0].get('role') == 'system':
                messages[0]['content'] += '\n'+self.nothink
            else:
                messages.insert(0, {'role': 'system', 'content': self.nothink})
        progress = current_progress.get()
        body = {'model': options.model, 'messages': messages, 'tools': deepcopy(call.tools),
                'stream': progress is not None, 'think': options.think,
                'options': {'temperature': 0, 'num_predict': call.max_output, 'num_ctx': options.context}}
        if call.response_schema is not None:
            body['format'] = deepcopy(call.response_schema)
        if progress is not None:
            progress.emit('model_started')
        raw = await self.request('POST', '/api/chat', body, call.timeout, progress=progress)
        if not isinstance(raw.get('message'), dict):
            raise ProviderProtocolError(elapsed_s=raw['_transport']['elapsed_s'], status=raw['_transport']['status'])
        if progress is not None:
            progress.emit('model_finished')
        return raw  # Native tool_calls, done_reason, counts and provider durations intact.


@dataclass(frozen=True)
class OllamaModel:
    provider: AsyncOllama
    options: OllamaOptions
    identity: dict

    async def achat(self, call):
        return await self.provider.chat(call, self.options)

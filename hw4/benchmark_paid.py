"""Explicit paid comparison for the disposable public benchmark process only."""
import asyncio
import hashlib
import re
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
import json
import os
import threading
import time
from typing import NamedTuple

import httpx

from hw3.contracts import ROOT
from hw3.model import ModelError
from hw3.openai_adapter import DollarBudget, MODEL, final_wire_schema, wire_messages
from hw3.runtime_agent import DEFAULT_LIMITS
from hw4.observability import current_trace_id
from hw4.model_budget import _finish
from hw4.progress import current_progress
from hw4.provider import (ProviderCancelled, ProviderError, ProviderPoolTimeout, ProviderProtocolError,
                          ProviderRateLimit, ProviderServerError, ProviderTimeout)


SOURCE = 'https://developers.openai.com/api/docs/models/gpt-4o-mini'
NANO = Decimal(1_000_000_000)
# Independent total authorization shared by subsequent HW4 paid invocations.
BUDGET_PATH = ROOT / 'hw4/runtime/benchmark/paid-v1.sqlite3'


async def verify_published_tariff(client):
    """Fail closed on a changed/unavailable tariff or model context ceiling before paid dispatch."""
    try:
        response = await client.get(SOURCE + '.md')
        response.raise_for_status()
        page = response.text
        table = page.split('### Text tokens', 1)[1].split('## ', 1)[0]
        prices = re.findall(r'^\| (Input|Cached input|Output) \| \$([0-9.]+) \| 1M tokens \|\s*$', table, re.M)
        expected = {'Input':Decimal('.15'), 'Cached input':Decimal('.075'), 'Output':Decimal('.60')}
        if (len(prices) != 3 or {k:Decimal(v) for k,v in prices} != expected
                or MODEL not in page or '128,000 context window' not in page):
            raise ValueError()
    except (httpx.HTTPError, IndexError, InvalidOperation, ValueError):
        raise ValueError('paid_tariff_unverified') from None
    return {'source_url': SOURCE + '.md', 'retrieved_utc': datetime.now(timezone.utc).isoformat(),
            'sha256': hashlib.sha256(response.content).hexdigest()}


def authorized_cap(value):
    try:
        amount = Decimal(value)
        if not amount.is_finite() or not 0 < amount <= 1 or amount*NANO != (amount*NANO).to_integral_value():
            raise ValueError('invalid_paid_cap')
    except (TypeError, InvalidOperation):
        raise ValueError('invalid_paid_cap') from None
    return int(amount*NANO)


def measured_charge(usage, limit):
    """Integer nano-USD. A missing cached count leaves the price unknown."""
    cache_details = usage.get('prompt_tokens_details')
    if not isinstance(cache_details, dict):
        return None
    inp, cached, out = usage.get('prompt_tokens'), cache_details.get('cached_tokens'), usage.get('completion_tokens')
    if not all(type(n) is int for n in (inp,cached,out)) or not (0 <= cached <= inp <= 128000 and 0 <= out <= limit):
        return None
    return (inp-cached)*150 + cached*75 + out*600


class PaidOptions(NamedTuple):
    # Trusted upper bound on the complete tokenized input for this model snapshot.
    context: int = 128_000


def token_signal(usage, limit):
    signal = {}
    for wire, key, maximum in [('prompt_tokens', 'input_tokens', 128_000),
                               ('completion_tokens', 'output_tokens', limit)]:
        value = usage.get(wire)
        if type(value) is int and 0 <= value <= maximum:
            signal[key] = value
    return signal


class PaidComparison:
    identity = {'provider':'openai','tag':MODEL,'snapshot':MODEL,'digest':None}
    structured_final_with_tools = True
    options = PaidOptions()

    @staticmethod
    def wire_options():
        return {'model':MODEL, 'temperature':0, 'n':1, 'store':False, 'service_tier':'default', 'stream':True,
                'stream_options':{'include_usage':True}}

    @property
    def generation(self):
        return {**self.wire_options(), 'context':self.options.context, 'max_output':DEFAULT_LIMITS['output_tokens'],
                'parallel_tool_calls':False, 'final_schema':'json_schema_strict_when_requested'}

    @classmethod
    def from_cli(cls, directory, cap, tariff_date):
        if tariff_date != datetime.now(timezone.utc).date().isoformat():
            raise ValueError('verify_current_standard_tariff_first')
        key = os.environ.get('HW4_BENCH_OPENAI_API_KEY')
        if not key:
            raise ValueError('missing_dedicated_paid_benchmark_credential')
        return cls(directory, DollarBudget(BUDGET_PATH, authorized_cap(cap)), key, tariff_date)

    def __init__(self, directory, budget, key, tariff_date):
        self.directory, self.budget, self._key = directory, budget, key
        self.tariff = {'source_url':SOURCE,'model_id':MODEL,'verified_date':tariff_date,'currency':'USD',
                       'input_per_million':'0.15','cached_input_per_million':'0.075','output_per_million':'0.60'}
        self._file_lock = threading.Lock()

    def client_factory(self, config):
        return httpx.AsyncClient(base_url='https://api.openai.com/v1/', trust_env=False, follow_redirects=False,
                                 headers={'Authorization':'Bearer '+self._key})

    def model_factory(self, transport):
        self.client = transport.client
        return self

    def journal(self, name, row):
        with self._file_lock, (self.directory/name).open('a',encoding='utf8') as stream:
            stream.write(json.dumps(row, allow_nan=False, separators=(',',':'))+'\n')

    def reserve(self, trace_id, limit):
        call_id, ceiling = self.budget.reserve(limit)
        row = {'trace_id':trace_id,'call_id':call_id,'model_id':MODEL,'component':'model','reserved_nano_usd':ceiling}
        try:
            self.journal('reservations.jsonl',row)
        except OSError:
            self.budget.settle(call_id,0)
            raise
        return row

    def finish(self, row, usage, limit, *, dispatched=True):
        charge = measured_charge(usage,limit) if dispatched else 0
        if charge is not None:
            self.budget.settle(row['call_id'],charge)
        details = usage.get('prompt_tokens_details')
        counts = token_signal(usage, limit)
        cached = details.get('cached_tokens') if isinstance(details, dict) else None
        row.update(input_tokens=counts.get('input_tokens'), output_tokens=counts.get('output_tokens'),
                   cached_input_tokens=cached if type(cached) is int and 0 <= cached <= counts.get('input_tokens', 128_000)
                   else None)
        row.update(dispatched=dispatched, charge_nano_usd=charge,
                   retained_nano_usd=row['reserved_nano_usd'] if charge is None else 0)
        self.journal('billing.jsonl',row)

    async def achat(self, call):
        trace = current_trace_id()
        if not trace:
            raise ModelError('missing_benchmark_trace')
        body = {**self.wire_options(), 'messages':wire_messages(call.messages), 'max_tokens':call.max_output}
        if call.tools:
            body.update(tools=call.tools,parallel_tool_calls=False)
        if call.response_schema is not None:
            body['response_format'] = {'type':'json_schema','json_schema':{'name':'hw4_final','strict':True,
                                           'schema':final_wire_schema(call.response_schema)}}
        reservation = asyncio.create_task(asyncio.to_thread(self.reserve,trace,call.max_output))
        try:
            row = await asyncio.shield(reservation)
        except asyncio.CancelledError:
            # No transport started. Join an already running SQLite reservation and release it exactly once.
            row = await _finish(reservation)
            await _finish(asyncio.create_task(asyncio.to_thread(self.finish,row,{},call.max_output,dispatched=False)))
            raise
        usage = {}
        status = None
        dispatched = True
        start = time.perf_counter()
        progress = current_progress.get()
        try:
            if progress:
                progress.emit('model_started')
            async with self.client.stream('POST','chat/completions',json=body,timeout=call.timeout) as response:
                elapsed = time.perf_counter()-start
                status = response.status_code
                retry = response.headers.get('retry-after', '')
                retry = retry if retry.isascii() and retry.isdigit() and len(retry) <= 8 else None
                if status == 429:
                    raise ProviderRateLimit(elapsed_s=elapsed,status=status,retry_after=retry)
                if 500 <= status <= 599:
                    raise ProviderServerError(elapsed_s=elapsed,status=status,retry_after=retry)
                if status != 200:
                    raise ProviderError(elapsed_s=elapsed,status=status)
                result = await read_completion(response,usage,progress,start)
            counts = token_signal(usage, call.max_output)
            result.update(prompt_eval_count=counts.get('input_tokens'),eval_count=counts.get('output_tokens'))
            result['_transport'].update(status=status, elapsed_s=time.perf_counter()-start)
            if progress:
                progress.emit('model_finished')
            return result
        except asyncio.CancelledError:
            raise ProviderCancelled(status, token_signal(usage, call.max_output)) from None
        except ProviderError as exc:
            failure = exc
        except httpx.PoolTimeout:
            dispatched = False
            failure = ProviderPoolTimeout(elapsed_s=time.perf_counter()-start)
        except (httpx.TimeoutException, TimeoutError):
            failure = ProviderTimeout(elapsed_s=time.perf_counter()-start, status=status)
        except httpx.RequestError:
            failure = ProviderError(elapsed_s=time.perf_counter()-start, status=status)
        except (ValueError, KeyError, TypeError, AttributeError, RecursionError, ModelError):
            failure = ProviderProtocolError(elapsed_s=time.perf_counter()-start, status=status)
        finally:
            # Settlement is warranted only by observed billable usage. A lost reply keeps the full hold.
            settle = asyncio.create_task(asyncio.to_thread(self.finish,row,usage,call.max_output,dispatched=dispatched))
            try:
                await asyncio.shield(settle)
            except asyncio.CancelledError:
                await _finish(settle)
                raise ProviderCancelled(status, token_signal(usage, call.max_output)) from None
        failure.signal.update(token_signal(usage, call.max_output))
        raise failure


async def read_completion(response, usage, progress, start):
    parts, tools = [], {}
    finish = None
    done = False
    first_content = None
    size = 0
    async for line in response.aiter_lines():
        size += len(line)+1
        if size > 2_000_000:
            raise ProviderProtocolError(elapsed_s=time.perf_counter()-start,status=200)
        if not line.startswith('data:'):
            continue
        payload = line[5:].strip()
        if payload == '[DONE]':
            done = True
            break
        frame = json.loads(payload)
        if frame.get('model') != MODEL or 'error' in frame:
            raise ModelError('unexpected_provider_model_or_stream_error')
        choices = frame.get('choices')
        if not isinstance(choices, list) or (finish is not None and choices):
            raise ModelError('invalid_choice_frame')
        if frame.get('usage') is not None:
            if not isinstance(frame['usage'], dict) or choices or finish is None or usage:
                usage.clear()  # Conflicting/premature accounting cannot justify releasing a USD hold.
                raise ModelError('invalid_usage_frame')
            usage.update(frame['usage'])
        for choice in choices:
            if choice.get('index') != 0:
                raise ModelError('unexpected_choice')
            delta = choice['delta']
            if delta.get('content') is not None and not isinstance(delta['content'], str):
                raise ModelError('invalid_content_delta')
            if delta.get('content'):
                parts.append(delta['content'])
                if first_content is None:
                    first_content = time.perf_counter()-start
                    if progress:
                        progress.first_content()
            for item in delta.get('tool_calls',[]):
                index = item['index']
                if type(index) is not int or not 0 <= index < 64:
                    raise ModelError('invalid_tool_delta')
                tool = tools.setdefault(index,{'id':'','name':'','arguments':[]})
                if item.get('id'):
                    tool['id'] = item['id']
                fn = item.get('function',{})
                tool['name'] += fn.get('name') or ''
                tool['arguments'].append(fn.get('arguments') or '')
            if choice.get('finish_reason'):
                finish = choice['finish_reason']
    if finish is None or not done:
        raise ModelError('incomplete_paid_stream')
    message = {'role':'assistant','content':''.join(parts)}
    if tools:
        calls = []
        for index in sorted(tools):
            item = tools[index]
            args = json.loads(''.join(item['arguments']))
            if not isinstance(args,dict):
                raise ModelError('invalid_tool_arguments')
            calls.append({'id':item['id'],'type':'function','function':{'name':item['name'],'arguments':args}})
        message['tool_calls'] = calls
    return {'message':message,'done_reason':finish,'done':True,'_transport':{'first_content_s':first_content}}

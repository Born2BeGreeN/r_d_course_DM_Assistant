"""Explicit paid profile, fixed endpoint, durable pre-dispatch USD reservations."""
from copy import deepcopy
from contextlib import contextmanager
import json
import os
from pathlib import Path
import sqlite3
import time
import urllib.error
import urllib.request
import uuid

from hw3.contracts import ROOT
from hw3.model import ModelError, CostBudgetExceeded

MODEL = 'gpt-4o-mini-2024-07-18'
PRICE = {'currency': 'USD', 'input_per_million': .15, 'cached_input_per_million': .075,
         'output_per_million': .60, 'basis': 'https://developers.openai.com/api/docs/models/gpt-4o-mini',
         'verified_date': '2026-12-07'}
LEDGER = ROOT/'hw3/runtime/openai_20261207_1usd.sqlite3'


class DollarBudget:
    """Integer nano-USD. Unknown outcomes retain the entire reservation, including after restart."""
    def __init__(self, path=None, cap=1_000_000_000):
        if type(cap) is not int or not 0 < cap <= 1_000_000_000:
            raise ValueError('Budget may not exceed authorized USD 1')
        if path is None:
            configured=os.environ.get('HW3_BUDGET_DB')
            path=Path(configured) if configured else LEDGER
            if configured:
                if not path.is_absolute() or not path.is_file():
                    raise ValueError('HW3_BUDGET_DB must name an existing absolute budget ledger')
                db=sqlite3.connect(path)
                try:
                    if db.execute('SELECT cap FROM budget WHERE id=1').fetchone()!=(cap,):
                        raise ValueError('Existing authorization cap cannot change')
                    db.execute('SELECT id,reserved,actual,state FROM calls LIMIT 0')
                finally:
                    db.close()
        self.path = path
        path.parent.mkdir(parents=True, exist_ok=True)
        with self.connect() as db:
            db.execute('CREATE TABLE IF NOT EXISTS budget (id INTEGER PRIMARY KEY CHECK(id=1), cap INTEGER NOT NULL)')
            db.execute('INSERT OR IGNORE INTO budget VALUES (1,?)', (cap,))
            if db.execute('SELECT cap FROM budget').fetchone()[0] != cap:
                raise ValueError('Existing authorization cap cannot change')
            db.execute('CREATE TABLE IF NOT EXISTS calls (id TEXT PRIMARY KEY, reserved INTEGER NOT NULL, actual INTEGER, state TEXT NOT NULL)')

    @contextmanager
    def connect(self):
        db=sqlite3.connect(self.path, timeout=10)
        try:
            with db:
                yield db
        finally:
            db.close()

    def reserve(self, max_output):
        if type(max_output) is not int or not 1 <= max_output <= 16384:
            raise ValueError('Invalid output reservation')
        ceiling = 128000*150 + max_output*600
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            charged = db.execute('SELECT COALESCE(SUM(COALESCE(actual,reserved)),0) FROM calls').fetchone()[0]
            cap = db.execute('SELECT cap FROM budget').fetchone()[0]
            if charged + ceiling > cap:
                raise CostBudgetExceeded('cost_budget')
            call = uuid.uuid4().hex
            db.execute('INSERT INTO calls VALUES (?,?,NULL,?)', (call, ceiling, 'reserved_or_unknown'))
        return call, ceiling

    def settle(self, call, actual):
        with self.connect() as db:
            db.execute('BEGIN IMMEDIATE')
            row = db.execute('SELECT reserved,actual FROM calls WHERE id=?', (call,)).fetchone()
            if row is None or row[1] is not None or type(actual) is not int or not 0 <= actual <= row[0]:
                raise ModelError('invalid_billing_usage')
            db.execute('UPDATE calls SET actual=?,state=? WHERE id=?', (actual, 'measured', call))

    def summary(self):
        with self.connect() as db:
            actual, reserved, count = db.execute('SELECT COALESCE(SUM(actual),0),COALESCE(SUM(CASE WHEN actual IS NULL THEN reserved ELSE 0 END),0),COUNT(*) FROM calls').fetchone()
            cap = db.execute('SELECT cap FROM budget').fetchone()[0]
        return {'authorized_usd':cap/1e9, 'measured_usd':actual/1e9,
                'unknown_reserved_usd':reserved/1e9, 'remaining_safe_usd':(cap-actual-reserved)/1e9,
                'dispatched_or_reserved_calls':count}


def api_key():
    value = os.environ.get('OPENAI_API_KEY')
    if value:
        return value
    # Explicit local worktree or repository .env; never copy into subprocess environments.
    for path in (ROOT/'.env', ROOT.parents[1]/'.env'):
        if not path.is_file():
            continue
        for line in path.read_text(encoding='utf-8-sig').splitlines():
            name, sep, value = line.partition('=')
            if sep and name.strip() == 'OPENAI_API_KEY':
                value = value.strip()
                if len(value)>1 and value[0] == value[-1] and value[0] in ('"', "'"):
                    value = value[1:-1]
                if value:
                    return value
    raise ModelError('OPENAI_API_KEY_missing_in_environment_or_local_env')


def wire_messages(messages):
    result, pending = [], []
    def cancel_pending():
        while pending:
            item = pending.pop(0)
            result.append({'role':'tool','tool_call_id':item['id'],
                           'content':'Host did not execute this call. No evidence or success is available.'})
    for message in messages:
        role = message['role']
        if role == 'tool':
            name = message.get('tool_name')
            match = next((p for p in pending if p['name']==name), None)
            if match is None:
                raise ModelError('unmatched_tool_result')
            pending.remove(match)
            result.append({'role':'tool','tool_call_id':match['id'],'content':message['content']})
            continue
        cancel_pending()
        row = {'role':role, 'content':message.get('content') or ''}
        if message.get('tool_calls'):
            row['tool_calls'] = []
            for index, call in enumerate(message['tool_calls']):
                cid = call.get('id') or f'call_{len(result)}_{index}'
                function = call['function']
                row['tool_calls'].append({'id':cid,'type':'function','function':{
                    'name':function['name'],'arguments':json.dumps(function['arguments'],ensure_ascii=False)}})
                pending.append({'id':cid,'name':function['name']})
        result.append(row)
    cancel_pending()
    return result


def final_wire_schema(value):
    # API subset only; all original length/size constraints remain enforced locally.
    if isinstance(value, dict):
        return {k:final_wire_schema(v) for k,v in value.items()
                if k not in ('minLength','maxLength','minItems','maxItems','$schema','$id')}
    if isinstance(value,list):
        return [final_wire_schema(v) for v in value]
    return value


class OpenAIAdapter:
    def __init__(self, budget, key=None, transport=None):
        self.budget, self._key = budget, key if key is not None else api_key()
        self.transport = transport or self._request
        self.response_schema, self.calls = None, []
        self.structured_final_with_tools = True
        self.identity = {'provider':'openai','tag':MODEL,'digest':None,'snapshot':MODEL}

    def _request(self, body, timeout):
        request = urllib.request.Request('https://api.openai.com/v1/chat/completions',
            data=json.dumps(body,ensure_ascii=False).encode('utf-8'),
            headers={'Authorization':'Bearer '+self._key,'Content-Type':'application/json'}, method='POST')
        # No proxy/provider substitution, no SDK retries, no raw error-body logging.
        try:
            with urllib.request.urlopen(request, timeout=timeout) as response:
                raw = response.read(2_000_001)
                if len(raw)>2_000_000:
                    raise ModelError('provider_response_too_large')
                return json.loads(raw)
        except urllib.error.HTTPError as error:
            raise ModelError('openai_http_'+str(error.code)) from None
        except urllib.error.URLError:
            raise ModelError('openai_transport_failure') from None

    def chat(self, messages, tools, max_output, context, timeout):
        if timeout <= 0:
            raise TimeoutError('model_timeout')
        started = time.monotonic()
        body = {'model':MODEL,'messages':wire_messages(messages),'temperature':0,
                'max_tokens':max_output,'store':False}
        if tools:
            body.update(tools=deepcopy(tools), parallel_tool_calls=False)
        if self.response_schema is not None:
            body['response_format']={'type':'json_schema','json_schema':{'name':'hw3_final',
                'strict':True,'schema':final_wire_schema(self.response_schema)}}
        call, reserve = self.budget.reserve(max_output)
        entry = {'call':len(self.calls)+1,'billing_call_id':call,'input_tokens':None,'output_tokens':None,
                 'api_charge_usd':None,'reserved_upper_usd':reserve/1e9,'local_api_charge_usd':0,
                 'hardware_cost_usd':None,'settings':{'model':MODEL,'temperature':0,'max_tokens':max_output,
                 'timeout_s':timeout,'context_window':128000,'driver_context_argument':context,
                 'structured_final':self.response_schema is not None,'parallel_tool_calls':False,'transport_retries':0}}
        self.calls.append(entry)
        try:
            raw = self.transport(body, max(.001,timeout-(time.monotonic()-started)))
            usage=raw.get('usage',{}); inp=usage.get('prompt_tokens'); out=usage.get('completion_tokens')
            cached=usage.get('prompt_tokens_details',{}).get('cached_tokens',0)
            if (type(inp) is not int or type(out) is not int or type(cached) is not int
                    or not 0<=cached<=inp<=128000 or not 0<=out<=max_output):
                raise ModelError('provider_usage_unknown_or_invalid')
            cost=(inp-cached)*150+cached*75+out*600
            self.budget.settle(call,cost)
            entry.update(input_tokens=inp,output_tokens=out,cached_input_tokens=cached,api_charge_usd=cost/1e9,
                         returned_model=raw.get('model'),provider_request_id=raw.get('id'))
            if raw.get('model') != MODEL:
                raise ModelError('unexpected_provider_model')
            choice=raw['choices'][0]; source=choice['message']
            message={'role':'assistant','content':source.get('content') or ''}
            calls=[]
            for tool in source.get('tool_calls',[]):
                function=tool['function']
                arguments=json.loads(function['arguments'])
                if type(arguments) is not dict:
                    raise ModelError('provider_tool_arguments_not_object')
                calls.append({'id':tool['id'],'type':'function','function':{
                    'name':function['name'],'arguments':arguments}})
            if calls:
                message['tool_calls']=calls
            entry.update(outcome='returned',done_reason=choice.get('finish_reason'),
                         tool_call_count=len(calls),content_chars=len(message['content']))
            return {'message':message,'prompt_eval_count':inp,'eval_count':out,'done_reason':choice.get('finish_reason')}
        except Exception as error:
            entry.update(outcome='failed',error_type=type(error).__name__)
            if isinstance(error,ModelError):
                entry['error_code']=str(error)  # fixed adapter codes, never raw provider error bodies
            raise
        finally:
            entry['duration_s']=round(time.monotonic()-started,6)

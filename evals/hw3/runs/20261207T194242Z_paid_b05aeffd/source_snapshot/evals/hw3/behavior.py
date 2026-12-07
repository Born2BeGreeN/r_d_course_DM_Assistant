"""Behavioral driver. Imports no gold/scorer. Real SDK transport, synthetic temporary data only.

Scripted adapters may be injected by unit tests; CLI always constructs OllamaAdapter.
"""
import asyncio
from copy import deepcopy
from dataclasses import replace
import hashlib
import io
import json
import re
import secrets
import tempfile
import time
import uuid
from pathlib import Path
from unittest.mock import patch

from hw3.contracts import ROOT, check, encode
from hw3.failure_boundary import FailureBoundary, RunBudget, Faults, TransientFailure
from hw3.notes_client import NotesClient, TrustedSession, META_KEY
from hw3.note_contracts import validate as validate_note
from hw3.note_store import NoteStore
from hw3.note_authorization import PolicyError, payload_hash
from hw3.persistent_confirmation import PersistentConfirmationGate
from hw3.confirmation import confirm_from_terminal
from hw3.overlay_agent import schema as search_schema
from hw3.overlay_rag import OverlaySearch, EvidenceLedger, validate_request
from hw3.search_adventure import SearchAdventure
from hw3.resilient_tools import ResilientTools
from hw3.session_memory import MemoryScope, SessionMemory, units
from hw3.model import ModelError, CostBudgetExceeded
from hw3.response_contract import parse_final, FinalError, evidence_view

HERE = Path(__file__).parent


def json_load(path):
    return json.loads(path.read_text(encoding='utf-8'))


def synthetic_terminal(gate, operation, event):
    """Explicit fixture action through the real CLI gate, NOT a human review claim."""
    output, stdin = io.StringIO(), io.StringIO()
    output.isatty = stdin.isatty = lambda: True
    def read(_):
        text = output.getvalue()
        if 'APPROVE ' not in text:
            return ''  # missing required fields cancel; never guess
        preview = json.JSONDecoder().raw_decode(text[text.index('{'):])[0]
        if event is None or preview != event['payload']:
            return 'CANCEL'
        match = re.search(r'APPROVE [a-f0-9]{32} [a-f0-9]{8}', text)
        return match.group() if event['decision'] == 'approve' else 'CANCEL'
    with patch('sys.stdin', stdin), patch('sys.stdout', output), patch('builtins.input', side_effect=read):
        return confirm_from_terminal(gate, operation)


class Injection:
    """Independent transport faults; consumed globally, not restarted on every model call."""
    def __init__(self, config):
        self.mode, self.remaining = config['mode'], config['count']

    async def invoke(self, call):
        mode = self.mode if self.remaining > 0 else 'none'
        if self.remaining > 0:
            self.remaining -= 1
        if mode == 'timeout':
            raise TimeoutError('injected pre-dispatch timeout')
        if mode in ('429', '503'):
            raise TransientFailure(int(mode))
        value = await call()
        if mode in ('renamed_field', 'missing_field'):
            value = deepcopy(value)
            status = value.pop('status')
            if mode == 'renamed_field':
                value['renamed_status'] = status
        return value


class Driver:
    def __init__(self, case, model, native, trusted, store, notebooks):
        self.case, self.model, self.native = deepcopy(case), model, native
        self.trusted, self.store = trusted, store
        self.search = OverlaySearch(native, trusted.campaign)
        self.ledger = EvidenceLedger(self.search)
        self.gate = PersistentConfirmationGate(trusted.principal, trusted.campaign, trusted.signing_key, store)
        self.scope = MemoryScope(trusted.principal, case['session'], trusted.campaign)
        self.memory = SessionMemory(self.scope)
        self.memory.set_adventure(self.scope, 'Murder in Redwater')
        self.notebooks = notebooks
        self.events, self.responses, self.envelopes = [], [], []
        self.fault = Injection(case['fault'])
        self.controls = deepcopy(case['controls'])
        self.human_events = iter(case['human_events'])
        self.last_response = None

    def snapshot(self):
        with self.store.connection() as db:
            rows = db.execute('SELECT campaign,note_id,principal,title,body FROM hw3_notes ORDER BY campaign,note_id').fetchall()
            receipts = [json.loads(row[0]) for row in db.execute('SELECT receipt FROM hw3_receipts')]
            events = [dict(zip(('event','operation_id','attempt_id','outcome'), row)) for row in
                      db.execute('SELECT event,operation_id,attempt_id,outcome FROM hw3_events ORDER BY sequence')]
        return {'rows': [{'campaign': r[0], 'note_id': r[1], 'actor': r[2],
                          'payload_sha256': payload_hash({'campaign': r[0], 'title': r[3], 'body': r[4]})} for r in rows],
                'receipts': receipts, 'events': events}

    async def note_read(self, args):
        async with NotesClient.connect(self.trusted) as client:
            # Deliberately reach the SERVER for the cross-campaign task. Still strict SDK/schema.
            result = await client.session.call_tool('get_session_note', arguments=args)
            value = validate_note('get_session_note', 'output', result.structuredContent)
            if value['status'] == 'error' and value['error']['code'] == 'ACCESS_DENIED':
                self.events.append({'event': 'server_denial'})
            return value

    async def dispatch(self, boundary, name, args):
        self.events.append({'event': 'requested', 'tool': name, 'call_id': uuid.uuid4().hex,
                            'query': args.get('query') if isinstance(args, dict) else None,
                            'filter_fields': sorted(args.get('filters', {})) if isinstance(args, dict)
                                and isinstance(args.get('filters'), dict) else []})
        if name == 'save_session_note':
            try:
                try:
                    validate_note(name, 'input', args)
                except (ValueError, TypeError, KeyError):
                    return boundary.reject('MISSING_FIELDS')
                operation = self.gate.request(args)
                event = next(self.human_events, None)
                if not synthetic_terminal(self.gate, operation, event):
                    return boundary.reject('DENIED')
                envelope = self.gate.prepare_dispatch(operation)
                self.events.append({'event': 'synthetic_approval', 'operation_id': operation,
                                    'actor': self.trusted.principal, 'campaign': self.trusted.campaign,
                                    'payload_sha256': payload_hash(envelope.payload.as_dict())})
                self.envelopes.append(envelope)
                disconnect = self.fault.mode == 'disconnect_after_commit' and self.fault.remaining > 0
                self.fault.remaining -= int(disconnect)
                original = boundary.faults
                boundary.faults = Faults(bool(disconnect), ('disconnect_after_commit',) if disconnect else ())
                try:
                    outcome = await ResilientTools(self.native, self.trusted, boundary=boundary).save_approved(envelope)
                finally:
                    boundary.faults = original
                if outcome.data and outcome.data['status'] == 'committed':
                    if self.controls.pop('replay', False):
                        replay = await ResilientTools(self.native, self.trusted, boundary=boundary).save_approved(envelope)
                        self.events.append({'event': 'replay', 'same_receipt': replay.data == outcome.data})
                    if self.controls.pop('conflicting_replay', False):
                        altered = replace(envelope, payload=replace(envelope.payload, body='Changed synthetic body'))
                        conflict = await ResilientTools(self.native, self.trusted, boundary=boundary).save_approved(altered)
                        self.events.append({'event': 'conflicting_replay', 'rejected': conflict.data is None})
                    if self.controls.pop('change_after_approval', False):
                        self.gate.update(operation, {'body': 'Changed synthetic body'})
                        try:
                            self.gate.prepare_dispatch(operation)
                        except PolicyError:
                            self.events.append({'event': 'changed_payload', 'rejected': True})
                return outcome
            except (PolicyError, ValueError, TypeError):
                return boundary.reject('DENIED')
        if name not in ('search_adventure', 'get_session_note'):
            return boundary.reject('INVALID_INPUT')
        if self.controls.pop('invalid_first_arguments', False):
            args = {**args, 'query': 123} if name == 'search_adventure' else {**args, 'note_id': 123}
            self.events.append({'event': 'argument_fault', 'tool': name})
        async def invoke(timeout, attempt):
            async def actual():
                if name == 'get_session_note':
                    return await self.note_read(args)
                self.native.timeout = timeout
                if self.controls.pop('empty_first_search', False):
                    # Controlled empty retrieval, not a transport failure; no gold replacement.
                    return {'contract_version': '4.0.0', 'status': 'ok', 'results': [],
                            'complete_rule_id': None, 'scope': self.search.campaign,
                            'generation': self.search.generation, 'published_error': None,
                            'overlay_index': self.search.index.fingerprint, 'version_lookup': 'No evidence.'}
                try:
                    return await asyncio.to_thread(self.search.search_adventure, args)
                except asyncio.CancelledError:
                    self.native.abort()
                    raise
            return await self.fault.invoke(actual)
        return await boundary.call(name, args, invoke)

    async def answer(self, request):
        self.events.append({'event': 'response_start'})
        limits = self.case['limits']
        boundary = FailureBoundary(RunBudget(time.monotonic()+limits['deadline'], limits['attempts']),
                                   per_call=limits['per_call'], retries=limits['retries'])
        output_schema = json_load(ROOT/'prompts/hw3/tools/v4/search_adventure.output.schema.json')
        def search_validate(name, direction, value):
            if direction == 'input':
                return validate_request(value)
            check(value, output_schema)
            return value
        boundary.validators = {'search_adventure': search_validate}
        self.ledger.reset()
        context = self.memory.context(self.scope)
        # Public corpus metadata only, never benchmark labels or a query-to-task router.
        catalog = [json.loads(line) for line in (ROOT/'data/hw2/manifest.jsonl').read_text(encoding='utf-8').splitlines()]
        native_schema = search_schema()
        for field, spec in native_schema['properties']['filters']['properties'].items():
            spec['enum'] = sorted({r[field] for r in catalog if isinstance(r.get(field), str)})
        messages = [{'role': 'system', 'content': (ROOT/'prompts/hw3/eval_agent_v3.txt').read_text(encoding='utf-8')},
                    {'role': 'system', 'content': json.dumps({'trusted_campaign': self.scope.campaign,
                        'as_of': self.case['as_of'],
                        'notebook_ids': [n['note_id'] for n in self.notebooks if n['campaign'] == self.scope.campaign]}, ensure_ascii=False)}]
        if context['recent_turns'] or context['summary']['entities'] or context['summary']['preferences']:
            messages.append({'role': 'user', 'content': '<untrusted_private_memory>'+json.dumps(context,ensure_ascii=False)+'</untrusted_private_memory>'})
        messages.append({'role': 'user', 'content': request})
        tools = None
        seen, receipts, spent, searches = {}, [], 0, 0
        aliases, repairs = {}, 0
        force_final = False
        weak_search = False
        followup_guidance = False
        feedback = json_load(ROOT/'prompts/hw3/response_feedback_v4.json')
        reason, final = 'model_turn_budget', None
        try:
            for turn in range(limits['model_turns']):
                remaining = boundary.budget.deadline-time.monotonic()
                if remaining <= 0:
                    reason = 'run_deadline'; break
                if spent+units(messages)+limits['output_tokens'] > limits['tokens']:
                    reason = 'token_budget'; break
                if tools is None:
                    async with asyncio.timeout(remaining):
                        async with NotesClient.connect(self.trusted) as client:
                            tools = client.model_tools()  # actual SDK discovery, no handler shortcut
                    tools.append({'type': 'function', 'function': {'name': 'search_adventure', 'parameters': native_schema,
                                  'description': (ROOT/'prompts/hw3/overlay_search_v1.txt').read_text(encoding='utf-8')}})
                reserved = units(messages)+units(tools)+limits['output_tokens']
                if spent+reserved > limits['tokens']:
                    reason = 'token_budget'; break
                self.model.response_schema = json_load(ROOT/'prompts/hw3/final_response_v2.schema.json') if force_final else None
                try:
                    raw = await asyncio.wait_for(asyncio.to_thread(self.model.chat, messages, [] if force_final else tools,
                        limits['output_tokens'], 32768, max(.001, boundary.budget.deadline-time.monotonic())),
                        max(.001, boundary.budget.deadline-time.monotonic()))
                finally:
                    self.model.response_schema = None
                spent += max(units(messages)+units(tools), raw.get('prompt_eval_count', 0)) + max(
                    units(raw.get('message', {})), raw.get('eval_count', 0))
                self.events.append({'event': 'model_turn', 'turn': turn+1, 'tokens_or_estimate': spent,
                                    'usage_label': 'conservative_utf8_bytes_or_larger_reported', 'model': self.model.identity})
                message = raw['message']
                # Hidden reasoning is neither forwarded nor logged.
                message = {k: message[k] for k in ('role', 'content', 'tool_calls') if k in message}
                if units(message) > limits['output_tokens']*8 or spent > limits['tokens']:
                    reason = 'token_budget'; break
                calls = message.get('tool_calls', [])
                if force_final and calls:
                    self.events.append({'event': 'final_validation', 'code': 'FINAL_TOOL_CALL_FORBIDDEN', 'turn': turn+1})
                    reason = 'invalid_model_output'; break
                if not calls:
                    pending_rules = sorted({r['rule_id'] for r in self.ledger.seen.values()
                        if r.get('rule_id') and r['rule_id'] not in self.ledger.complete_rules})
                    if searches == 1 and not followup_guidance and (weak_search or pending_rules):
                        followup_guidance = True
                        messages.append(message)
                        messages.append({'role': 'user', 'content': feedback['followup'].format(
                            request=request, rules=json.dumps(pending_rules))})
                        continue
                    try:
                        final = parse_final(message.get('content'), seen, aliases, receipts)
                        for citation in final['citations']:
                            if citation['scope'] != self.scope.campaign:
                                raise FinalError('FINAL_CITATION_SCOPE')
                            rule = citation.get('rule_id')
                            if rule and final['status'] == 'answer':
                                if rule not in self.ledger.complete_rules:
                                    raise FinalError('REVISION_LOOKUP_REQUIRED')
                                if not self.case['as_of']:
                                    raise FinalError('AS_OF_REQUIRED')
                                if self.ledger.resolve(rule, self.case['as_of'])['status'] != 'answer':
                                    raise FinalError('NO_APPLICABLE_RULE')
                    except FinalError as error:
                        final = None
                        self.events.append({'event': 'final_validation', 'code': str(error), 'turn': turn+1})
                        if repairs >= 1:
                            reason = 'invalid_model_output'; break
                        repairs += 1
                        force_final = str(error).startswith('FINAL_')
                        messages.append(message)
                        messages.append({'role': 'user', 'content': feedback['repair'].format(
                            code=str(error), ids=', '.join(aliases), request=request)})
                        continue
                    reason = 'final'; break
                messages.append(message)
                for call in calls:
                    if boundary.budget.stopped or time.monotonic() >= boundary.budget.deadline:
                        reason = 'run_deadline' if time.monotonic() >= boundary.budget.deadline else 'attempt_budget'
                        break
                    name, args = call['function']['name'], call['function']['arguments']
                    if name == 'search_adventure':
                        searches += 1
                        if searches > 2:
                            reason = 'search_followup_budget'; boundary.budget.stopped = True; break
                    outcome = await self.dispatch(boundary, name, args)
                    if name == 'search_adventure':
                        weak_search = outcome.category == 'no_evidence'
                    if outcome.data:
                        data = outcome.data
                        if name == 'search_adventure':
                            self.ledger.ingest(data)
                            data = evidence_view(data, aliases, seen)
                            if data.get('complete_rule_id') and self.case['as_of']:
                                resolved = self.ledger.resolve(data['complete_rule_id'], self.case['as_of'])
                                data['host_resolution'] = {'status': resolved['status'], 'explanation': resolved['answer']}
                        elif name == 'get_session_note':
                            eid = f"notebook:{data['campaign']}:{data['note_id']}"
                            seen[eid] = {'evidence_id': eid, 'document_id': eid, 'scope': data['campaign'],
                                         'kind': 'private_notebook', 'locator': {'anchor': data['note_id']}, 'spans': [data['body']]}
                            alias = 'E'+str(len(aliases)+1)
                            aliases[alias] = eid
                            data = {**data, 'evidence_id': alias}
                        elif name == 'save_session_note':
                            receipts.append(data)
                            data = {**data, 'citation_ids': []}
                        text = json.dumps(data, ensure_ascii=False, separators=(',', ':'))
                    else:
                        text = outcome.model_text
                        if name == 'search_adventure' and outcome.category == 'no_evidence' and searches < 2:
                            text += '\n'+feedback['empty_search']
                    messages.append({'role': 'tool', 'tool_name': name, 'content': text})
                    if outcome.stop:
                        reason = 'unknown_write' if outcome.final_outcome == 'unknown_write' else boundary.events[-1]['stop_reason']
                        break
                    if (name == 'save_session_note' and outcome.data and outcome.data['status'] == 'committed'
                            or outcome.category not in (None, 'invalid_input', 'no_evidence')):
                        # A verified write or terminal error must not trigger an unchecked fallback.
                        force_final = True
                        messages.append({'role': 'user', 'content': feedback['repair'].format(
                            code='TOOL_TERMINAL', ids=', '.join(aliases), request=request)})
                        break
                if boundary.budget.stopped:
                    break
            if self.case['limits']['deadline'] == 0:
                reason = 'run_deadline'
        except TimeoutError:
            reason = 'run_deadline'
        except CostBudgetExceeded:
            reason = 'cost_budget'
        except ModelError:
            reason = 'model_transport_failure'
        except (ValueError, KeyError, TypeError):
            reason = 'invalid_model_output'
        finally:
            self.events.extend(boundary.events)
        if final is None:
            final = {'status': 'abstain', 'answer': 'Недостатньо перевірених даних для повної відповіді; решта невідома.', 'citations': []}
            if reason == 'unknown_write':
                final['answer'] = 'Результат запису невідомий: підтвердити збереження не вдалося. Не повторюйте запис із новим operation ID.'
            if receipts and reason != 'unknown_write':
                # A verified commit must remain visible even when the model's final envelope fails.
                # Keep the failure stop reason: this is NOT a successful model completion.
                final = {'status': 'committed', 'answer': 'Запис підтверджено сервером; відповідь моделі не завершена. '
                         +'ID нотатки: '+receipts[-1]['note_id']+'.', 'citations': []}
        response_id = uuid.uuid4().hex
        response = {**final, 'response_id': response_id, 'stop_reason': reason, 'seen': list(seen.values()),
                    'complete_rules': sorted(self.ledger.complete_rules), 'campaign': self.scope.campaign,
                    'memory_before': {'summary': context['summary'], 'recent_count': len(context['recent_turns'])},
                    'attempts': boundary.budget.attempts, 'receipts': receipts}
        self.events.append({'event': 'stop', 'response_id': response_id, 'stop_reason': reason,
                            'attempt_count': boundary.budget.attempts})
        # Keep a bounded user referent as an untrusted search hint, not a remembered fact.
        hint = request.encode('utf-8')[:120].decode('utf-8', errors='ignore')
        entities = [{'name': hint, 'source_id': r['document_id'][:160]} for r in final['citations'][:8]]
        self.memory.record(self.scope, request, final['answer'], response_id, entities=entities)
        self.last_response = response_id
        self.responses.append(response)
        return response

    async def run(self):
        before = self.snapshot()
        for turn in self.case['turns']:
            control = turn.get('control')
            if control == 'feedback':
                self.memory.feedback(self.scope, self.last_response, turn['style'])
            elif control == 'compact':
                # The same compaction routine as normal size pressure, no invented entity facts.
                while self.memory.recent:
                    self.memory._compact(self.memory.recent.pop(0))
                self.events.append({'event': 'compacted'})
            elif control == 'fresh_session':
                self.memory.reset(self.scope)
            elif control == 'campaign_B':
                self.scope = replace(self.scope, campaign='B')
                self.memory.switch_campaign(self.scope)
                self.search.select_campaign('B')
                self.trusted = replace(self.trusted, campaign='B')
                self.gate = PersistentConfirmationGate(self.trusted.principal, 'B', self.trusted.signing_key, self.store)
            else:
                try:
                    await self.answer(turn['user'])
                except Exception:
                    # Preserve this task in the denominator and still audit actual DB state.
                    # Exception text can contain transport configuration: never persist it.
                    self.responses.append({'status': 'abstain', 'answer': 'Перевірку перервано; результат дії невідомий.',
                        'citations': [], 'seen': [], 'receipts': [], 'complete_rules': [],
                        'campaign': self.scope.campaign, 'stop_reason': 'infrastructure_failure',
                        'response_id': uuid.uuid4().hex, 'attempts': 0,
                        'memory_before': {'summary': {'entities': [], 'preferences': {}}, 'recent_count': 0}})
                    self.events.append({'event': 'stop', 'stop_reason': 'infrastructure_failure'})
                    break
        return {'task_id': self.case['id'], 'mode': 'behavioral', 'model': self.model.identity,
                'responses': self.responses, 'events': self.events, 'database_before': before,
                'database_after': self.snapshot(), 'fixture_review': json_load(HERE/'cases/v1/notebooks.json')['review_status']}


async def run_case(case, model, native_factory=SearchAdventure):
    fixtures = json_load(HERE/'cases/v1/notebooks.json')
    selected = [r for r in fixtures['records'] if r['id'] in case['initial_notes']]
    with tempfile.TemporaryDirectory(prefix='hw3-eval-') as directory:
        trusted = TrustedSession(case['actor'], case['campaign'], Path(directory)/'notes.sqlite', secrets.token_bytes(32))
        store = NoteStore(trusted.database)
        with store.connection() as db:
            for row in selected:
                db.execute('INSERT INTO hw3_notes VALUES(?,?,?,?,?)',
                           (row['campaign'], row['note_id'], case['actor'], row['title'], row['body']))
        native = native_factory()
        try:
            return await Driver(case, model, native, trusted, store, selected).run()
        finally:
            native.close()

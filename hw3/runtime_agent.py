"""Shared production runtime for chat, demo and evaluation. No evaluator/gold imports."""
import asyncio
from copy import deepcopy
from dataclasses import replace
import json
import time
import uuid

from hw3.contracts import ROOT, check
from hw3.failure_boundary import FailureBoundary, RunBudget, Faults
from hw3.notes_client import NotesClient
from hw3.note_contracts import validate as validate_note
from hw3.note_authorization import PolicyError, payload_hash
from hw3.persistent_confirmation import PersistentConfirmationGate
from hw3.confirmation import confirm_from_terminal
from hw3.overlay_agent import schema as search_schema
from hw3.overlay_rag import OverlaySearch, EvidenceLedger, validate_request
from hw3.resilient_tools import ResilientTools
from hw3.session_memory import MemoryScope, SessionMemory, units
from hw3.model import ModelError, CostBudgetExceeded
from hw3.model_call import ModelCall, call_model
from hw3.response_contract import parse_final, FinalError, evidence_view
from hw3.presentation import one_sentence, partial_findings

DEFAULT_LIMITS={'model_turns':6,'attempts':6,'tokens':65536,'output_tokens':1536,
                'per_call':30,'deadline':180,'retries':1}


def json_load(path):
    return json.loads(path.read_text(encoding='utf-8'))


class AgentRuntime:
    def __init__(self, model, native, trusted, store, *, session, as_of=None,
                 limits=None, approval=confirm_from_terminal, adventure='Murder in Redwater', search=None,
                 memory_factory=SessionMemory):
        self.model,self.native,self.trusted,self.store=model,native,trusted,store
        self.session,self.as_of=session,as_of
        self.limits={**DEFAULT_LIMITS,**(limits or {})}
        if set(self.limits)!=set(DEFAULT_LIMITS):
            raise ValueError('UNKNOWN_RUNTIME_LIMIT')
        for name,maximum in {'model_turns':12,'attempts':12,'tokens':262144,'output_tokens':4096,
                             'per_call':120,'deadline':600,'retries':3}.items():
            value=self.limits[name]
            if type(value) not in (int,float) or not 0<=value<=maximum:
                raise ValueError('INVALID_RUNTIME_LIMIT')
        self.approval=approval
        self.search=search if search is not None else OverlaySearch(native,trusted.campaign)
        self.ledger=EvidenceLedger(self.search)
        self.gate=(PersistentConfirmationGate(trusted.principal,trusted.campaign,trusted.signing_key,store)
                   if store is not None else None)
        self.scope=MemoryScope(trusted.principal,session,trusted.campaign)
        self.memory=memory_factory(self.scope)
        if adventure:
            self.memory.set_adventure(self.scope,adventure)
        self.events,self.responses,self.envelopes=[],[],[]
        self.last_response=None

    def notebook_ids(self):
        with self.store.connection() as db:
            return [r[0] for r in db.execute('SELECT note_id FROM hw3_notes WHERE campaign=? ORDER BY note_id',
                                            (self.scope.campaign,))]

    async def notebook_ids_async(self):
        return self.notebook_ids()

    async def invalidate_approvals(self):
        self.gate.invalidate_all()

    async def model_call(self, call):
        return await asyncio.wait_for(call_model(self.model, call), call.timeout)

    def reset(self):
        self.gate.invalidate_all()
        self.memory.reset(self.scope)
        self.ledger.reset()
        self.gate=PersistentConfirmationGate(self.trusted.principal,self.scope.campaign,self.trusted.signing_key,self.store)
        self.last_response=None

    def switch_campaign(self, campaign):
        if campaign not in ('A','B'):
            raise ValueError('ACCESS_DENIED')
        self.gate.invalidate_all()
        self.scope=replace(self.scope,campaign=campaign)
        self.memory.switch_campaign(self.scope)
        self.search.select_campaign(campaign)
        self.trusted=replace(self.trusted,campaign=campaign)
        self.gate=PersistentConfirmationGate(self.trusted.principal,campaign,self.trusted.signing_key,self.store)
        self.last_response=None

    def feedback(self, response_id, style):
        self.memory.feedback(self.scope,response_id,style)

    def compact(self):
        while self.memory.recent:
            self.memory._compact(self.memory.recent.pop(0))
        self.events.append({'event':'compacted'})

    def connect_notes(self):
        return NotesClient.connect(self.trusted)

    async def note_read(self, args):
        async with self.connect_notes() as client:
            result=await client.session.call_tool('get_session_note',arguments=args)
            value=validate_note('get_session_note','output',result.structuredContent)
            self.events.append({'event':'mcp_stdio_result','tool':'get_session_note','status':value['status']})
            if value['status']=='error' and value['error']['code']=='ACCESS_DENIED':
                self.events.append({'event':'server_denial'})
            return value

    def approval_event(self):
        return 'approval_granted'

    def before_arguments(self, name, args):
        return args

    def write_faults(self):
        return Faults()

    async def after_write(self, boundary, operation, envelope, outcome):
        return outcome

    async def invoke_read(self, name, args, timeout):
        if name=='get_session_note':
            return await self.note_read(args)
        self.native.timeout=timeout
        try:
            return await asyncio.to_thread(self.search.search_adventure,args)
        except asyncio.CancelledError:
            self.native.abort()
            raise
        except Exception as error:
            import traceback
            self.events.append({'event':'native_exception','error_type':type(error).__name__,
                'frames':[{'function':f.name,'line':f.lineno} for f in traceback.extract_tb(error.__traceback__)[-4:]]})
            raise

    async def dispatch(self, boundary, name, args):
        self.events.append({'event':'requested','tool':name,'call_id':uuid.uuid4().hex,
            'query':args.get('query') if isinstance(args,dict) else None,
            'filter_fields':sorted(args.get('filters',{})) if isinstance(args,dict)
                and isinstance(args.get('filters'),dict) else []})
        if name=='save_session_note':
            try:
                try:
                    validate_note(name,'input',args)
                except (ValueError,TypeError,KeyError):
                    return boundary.reject('MISSING_FIELDS')
                operation=self.gate.request(args)
                if not self.approval(self.gate,operation):
                    return boundary.reject('DENIED')
                envelope=self.gate.prepare_dispatch(operation)
                self.events.append({'event':self.approval_event(),'operation_id':operation,
                    'actor':self.trusted.principal,'campaign':self.trusted.campaign,
                    'payload_sha256':payload_hash(envelope.payload.as_dict())})
                self.envelopes.append(envelope)
                original=boundary.faults
                boundary.faults=self.write_faults()
                try:
                    outcome=await ResilientTools(self.native,self.trusted,boundary=boundary).save_approved(envelope)
                finally:
                    boundary.faults=original
                return await self.after_write(boundary,operation,envelope,outcome)
            except (PolicyError,ValueError,TypeError):
                return boundary.reject('DENIED')
        if name not in ('search_adventure','get_session_note'):
            return boundary.reject('INVALID_INPUT')
        args=self.before_arguments(name,args)
        async def invoke(timeout,attempt):
            return await self.invoke_read(name,args,timeout)
        return await boundary.call(name,args,invoke)

    def source_catalog(self):
        return [json.loads(line) for line in (ROOT/'data/hw2/manifest.jsonl').read_text(encoding='utf-8').splitlines()]

    async def system_messages(self, context, catalog):
        return [{'role': 'system', 'content': (ROOT/'prompts/hw3/runtime_agent_v5.txt').read_text(encoding='utf-8')},
                    {'role': 'system', 'content': json.dumps({'trusted_campaign': self.scope.campaign,
                        'as_of': self.as_of,
                        'trusted_response_style':context['summary']['preferences'].get('overlay_answer_style','default'),
                        'notebook_ids': await self.notebook_ids_async(),
                        'synthetic_scoped_catalog': self.search.index.catalog(self.scope.campaign),
                        'public_catalog': [{k:r.get(k) for k in ('document_id','title','version')} for r in catalog]}, ensure_ascii=False)}]

    async def discover_tools(self, native_schema):
        async with self.connect_notes() as client:
            tools = client.model_tools()  # actual SDK discovery, no handler shortcut
            self.events.append({'event':'mcp_stdio_discovery','tools':sorted(client.advertised)})
        tools.append({'type': 'function', 'function': {'name': 'search_adventure', 'parameters': native_schema,
                       'description': (ROOT/'prompts/hw3/overlay_search_v1.txt').read_text(encoding='utf-8')}})
        return tools

    async def answer(self, request):
        if type(request) is not str or not 1 <= len(request.encode('utf-8')) <= 8000:
            raise ValueError('INVALID_REQUEST_SIZE')
        self.events.append({'event': 'response_start'})
        limits = self.limits
        boundary = FailureBoundary(RunBudget(time.monotonic()+limits['deadline'], limits['attempts']),
                                   per_call=limits['per_call'], retries=limits['retries'])
        output_schema = json_load(ROOT/'prompts/hw3/tools/v4_1/search_adventure.output.schema.json')
        def search_validate(name, direction, value):
            if direction == 'input':
                validate_request(value)
                if value.get('rule_id') and value['rule_id'] not in {
                        r.get('rule_id') for r in self.ledger.seen.values()}:
                    raise ValueError('UNSEEN_RULE_ID')
                return value
            check(value, output_schema)
            return value
        boundary.validators = {'search_adventure': search_validate}
        self.ledger.reset()
        generation = self.memory.generation
        context = self.memory.context(self.scope)
        if self.memory.generation != generation:
            await self.invalidate_approvals()
        catalog = self.source_catalog()
        native_schema = search_schema()
        for field, spec in native_schema['properties']['filters']['properties'].items():
            spec['enum'] = sorted({r[field] for r in catalog if isinstance(r.get(field), str)})
        messages = await self.system_messages(context, catalog)
        if context['recent_turns'] or context['summary']['entities'] or context['summary']['preferences']:
            messages.append({'role': 'user', 'content': '<untrusted_private_memory>'+json.dumps(context,ensure_ascii=False)+'</untrusted_private_memory>'})
        messages.append({'role': 'user', 'content': request})
        tools = None
        seen, receipts, spent, searches = {}, [], 0, 0
        aliases, repairs = {}, 0
        force_final = False
        action_started = False
        weak_search = False
        followup_guidance = False
        feedback = json_load(ROOT/'prompts/hw3/response_feedback_v8.json')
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
                        tools = await self.discover_tools(native_schema)
                reserved = units(messages)+units(tools)+limits['output_tokens']
                if spent+reserved > limits['tokens']:
                    reason = 'token_budget'; break
                call = ModelCall(messages, [] if force_final else tools,
                    limits['output_tokens'], 8192,
                    max(.001, boundary.budget.deadline-time.monotonic()),
                    json_load(ROOT/'prompts/hw3/final_response_v2.schema.json') if force_final else None)
                raw = await self.model_call(call)
                measured = all(type(raw.get(k)) is int and raw[k] >= 0
                               for k in ('prompt_eval_count','eval_count'))
                spent += (raw['prompt_eval_count']+raw['eval_count'] if measured else
                          units(messages)+units(tools)+units(raw.get('message', {})))
                self.events.append({'event': 'model_turn', 'turn': turn+1, 'tokens_or_estimate': spent,
                                    'usage_label': 'provider_measured' if measured else 'conservative_utf8_bytes_estimate', 'model': self.model.identity})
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
                    if searches == 1 and not force_final and not followup_guidance and (weak_search or pending_rules):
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
                                if not self.as_of:
                                    raise FinalError('AS_OF_REQUIRED')
                        resolved_rules=sorted({c.get('rule_id') for c in final['citations'] if c.get('rule_id')})
                        if resolved_rules and self.as_of and final['status'] in ('answer','abstain','clarify'):
                            resolutions=[self.ledger.resolve(rule,self.as_of) for rule in resolved_rules]
                            if any(rule not in self.ledger.complete_rules for rule in resolved_rules):
                                raise FinalError('REVISION_LOOKUP_REQUIRED')
                            ids={c['evidence_id'] for r in resolutions for c in r['citations']}
                            final={'status':'clarify' if any(r['status']=='conflict' for r in resolutions) else
                                   'abstain' if any(r['status']=='abstain' for r in resolutions) else 'answer',
                                   'answer':'\n'.join(r['answer'] for r in resolutions),
                                   'citations':[seen[eid] for eid in sorted(ids)]}
                            if len(final['answer'])>6000: raise FinalError('FINAL_SIZE')
                            self.events.append({'event':'host_rule_resolution','as_of':self.as_of,
                                'rules':resolved_rules,'outcome':final['status']})
                    except FinalError as error:
                        final = None
                        self.events.append({'event': 'final_validation', 'code': str(error), 'turn': turn+1})
                        if repairs >= 1 and (str(error) != 'FINAL_UNSUPPORTED_QUOTE' or repairs >= 2):
                            reason = 'invalid_model_output'; break
                        repairs += 1
                        # A malformed reply before any dispatch must not prevent the
                        # first required action. Once actions begin, repair is final-only;
                        # in particular it can never replay a write or reopen a denial.
                        force_final = force_final or action_started
                        messages.append(message)
                        messages.append({'role': 'user', 'content': feedback['repair'].format(
                            code=str(error), ids=', '.join(aliases), request=request)+'\n'+getattr(error,'repair_hint','')+
                            ('\n'+feedback['planning_repair'] if not force_final else '')})
                        continue
                    reason = 'final'; break
                messages.append(message)
                for call in calls:
                    if boundary.budget.stopped or time.monotonic() >= boundary.budget.deadline:
                        reason = 'run_deadline' if time.monotonic() >= boundary.budget.deadline else 'attempt_budget'
                        break
                    name, args = call['function']['name'], call['function']['arguments']
                    if name == 'search_adventure':
                        if searches >= 2:
                            reason = 'search_followup_budget'; boundary.budget.stopped = True; break
                    action_started = True
                    outcome = await self.dispatch(boundary, name, args)
                    if name == 'search_adventure':
                        if outcome.category != 'invalid_input': searches += 1
                        weak_search = outcome.category == 'no_evidence'
                    if outcome.data:
                        data = outcome.data
                        if name == 'search_adventure':
                            self.ledger.ingest(data)
                            rule_ids=sorted({r['rule_id'] for r in self.ledger.seen.values() if r.get('rule_id')})
                            if rule_ids:
                                native_schema['properties']['rule_id']['enum']=rule_ids
                            data = evidence_view(data, aliases, seen)
                            if data.get('complete_rule_id') and self.as_of:
                                resolved = self.ledger.resolve(data['complete_rule_id'], self.as_of)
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
                    tool_message = {'role': 'tool', 'tool_name': name, 'content': text}
                    if call.get('id') is not None:
                        tool_message['tool_call_id'] = call['id']
                    messages.append(tool_message)
                    if outcome.data and name in ('search_adventure','get_session_note'):
                        messages.append({'role':'user','content':feedback['after_read'].format(request=request)+
                            ('\n'+feedback['one_sentence'] if context['summary']['preferences'].get('overlay_answer_style')=='one_sentence' else '')})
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
                    if name == 'search_adventure' and searches >= 2:
                        # Reserve any remaining model turn for a validated answer,
                        # not a third search (including calls in this same batch).
                        force_final = True
                        self.events.append({'event': 'final_only', 'reason': 'search_limit'})
                        messages.append({'role': 'user', 'content': feedback['search_limit']})
                        break
                if boundary.budget.stopped:
                    break
            if self.limits['deadline'] == 0:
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
        if final['status']=='abstain' and not final['citations'] and reason in (
                'token_budget','model_turn_budget','run_deadline','attempt_budget','search_followup_budget'):
            final = partial_findings(seen,self.scope.campaign) or final
        if (final['status']=='answer' and final['citations'] and
                context['summary']['preferences'].get('overlay_answer_style')=='one_sentence'):
            final['answer']=one_sentence(final['answer'])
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
        if not entities:
            # Preserve the user's referent even after an unsuccessful answer. Empty source ID
            # explicitly grants no source authority; the next turn must search afresh.
            entities=[{'name':hint,'source_id':''}]
        self.memory.record(self.scope, request, final['answer'], response_id, entities=entities)
        self.last_response = response_id
        self.responses.append(response)
        return response


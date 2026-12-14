import asyncio
import json
import time

from hw3 import DEFAULT_LOCAL_MODEL
from hw3.agent import timed
from hw3.contracts import ROOT, encode, decode
from hw3.failure_boundary import FailureBoundary, RunBudget
from hw3.overlay_rag import EvidenceLedger, validate_request
from hw3.model import ModelError


def schema():
    result = json.loads((ROOT/'prompts/hw3/tools/v1/search_adventure.input.schema.json').read_text())
    result['properties']['rule_id'] = {'type': 'string', 'minLength': 1, 'maxLength': 128,
                                     'pattern': '^[a-z0-9.-]+$'}
    result['$id'] = 'urn:hw3:search_adventure:input:4.0.0'
    return result


class OverlayAgent:
    def __init__(self, model, search, *, deadline=120, tool_timeout=30, token_ceiling=65536, output_tokens=1024,
                 memory_prompt='v2', synthetic_only=False):
        self.model, self.search = model, search
        self.deadline, self.tool_timeout, self.token_ceiling = deadline, tool_timeout, token_ceiling
        self.ledger = EvidenceLedger(search)
        if type(output_tokens) is not int or not 256 <= output_tokens <= 4096:
            raise ValueError('INVALID_OUTPUT_RESERVATION')
        self.output_tokens = output_tokens
        if memory_prompt not in ('v2', 'v3'):
            raise ValueError('INVALID_MEMORY_PROMPT')
        self.memory_prompt = memory_prompt
        if synthetic_only and getattr(search.native, 'synthetic_only', False) is not True:
            raise ValueError('SYNTHETIC_BACKEND_REQUIRED')
        self.synthetic_only = synthetic_only

    def run(self, request, *, as_of=None, memory_context=None):
        self.ledger.reset()
        events = []
        started = time.monotonic()
        end = started+self.deadline
        budget = RunBudget(end, max_attempts=2)
        boundary = FailureBoundary(budget, per_call=self.tool_timeout, retries=0)
        spent = 0
        tools = [{'type': 'function', 'function': {'name': 'search_adventure', 'parameters': schema(),
                 'description': (ROOT/'prompts/hw3/overlay_search_v1.txt').read_text(encoding='utf-8')}}]
        if self.synthetic_only:
            tools[0]['function']['parameters']['properties'].pop('filters')
            tools[0]['function']['parameters']['required'] = ['query']
            tools[0]['function']['description'] = (ROOT/'prompts/hw3/overlay_synthetic_search_v1.txt').read_text(encoding='utf-8')
        prompt = f'overlay_agent_{self.memory_prompt}.txt' if memory_context is not None else 'overlay_agent_v1.txt'
        messages = [{'role': 'system', 'content': (ROOT/'prompts/hw3'/prompt).read_text(encoding='utf-8')},
                    {'role': 'user', 'content': encode({'request': request, 'trusted_campaign': self.search.campaign,
                                                       'as_of': as_of, 'private_memory_context': memory_context}).decode('utf-8')}]

        def finish(reason, result=None):
            events.append({'event': 'stop', 'reason': reason, 'writes': 0, 'proposals': 0, 'tags': 0,
                           'seen_ids': list(self.ledger.seen), 'tool_attempts': budget.attempts})
            return {**(result or {'status': 'abstain', 'answer': 'Недостатньо перевірених даних; потрібне уточнення.',
                                 'citations': []}), 'stop_reason': reason, 'events': events}

        try:
            from datetime import date
            if as_of is None:
                return finish('as_of_required', {'status': 'clarify', 'answer': 'Уточніть дату as-of.', 'citations': []})
            date.fromisoformat(as_of)
            if not isinstance(request, str) or not 1 <= len(request.encode('utf-8')) <= 8000:
                return finish('invalid_request')
            for turn in range(3):
                self.ledger.current()
                observed_rules = sorted({r['rule_id'] for r in self.ledger.seen.values() if r.get('rule_id')})
                properties = tools[0]['function']['parameters']['properties']
                if observed_rules:
                    properties['rule_id'] = {'type': 'string', 'enum': observed_rules}
                else:
                    properties.pop('rule_id', None)
                remaining = end-time.monotonic()
                if remaining <= 0:
                    return finish('deadline')
                reservation = len(encode(messages))+len(encode(tools))+4096+self.output_tokens
                if reservation > 32768:
                    return finish('context_budget')
                spent += reservation
                if spent > self.token_ceiling:
                    return finish('token_budget')
                response = timed(lambda: self.model.chat(messages, tools, self.output_tokens, 32768, remaining), remaining)
                self.ledger.current()
                events.append({'event': 'model_turn', 'turn': turn+1,
                               'model': dict(self.model.identity), 'output_cap': self.output_tokens,
                               'usage': {k: response[k] for k in ('prompt_eval_count', 'eval_count')
                                         if type(response.get(k)) is int},
                               'done_reason': response.get('done_reason') if response.get('done_reason') in ('stop', 'length') else 'other'})
                measured = sum(response.get(k, 0) for k in ('prompt_eval_count', 'eval_count'))
                spent += max(0, measured-reservation)
                if spent > self.token_ceiling or response.get('eval_count', 0) > self.output_tokens:
                    return finish('token_budget')
                if time.monotonic() >= end or response.get('done_reason') == 'length':
                    return finish('model_limit')
                message = response['message']
                if message.get('role') != 'assistant':
                    return finish('invalid_model_response')
                calls = message.get('tool_calls', [])
                if calls:
                    if turn >= 2 or len(calls) != 1:
                        return finish('followup_limit')
                    function = calls[0]['function']
                    if function['name'] != 'search_adventure':
                        return finish('untrusted_action_rejected')
                    arguments = function['arguments']
                    model_arguments = arguments
                    try:
                        if self.synthetic_only:
                            if type(arguments) is not dict or set(arguments)-{'query','rule_id'}:
                                raise ValueError('SYNTHETIC_ARGUMENTS_REQUIRED')
                            arguments = {**arguments, 'filters': {}}
                        validate_request(arguments)
                        if self.synthetic_only and arguments['filters'] != {}:
                            raise ValueError('SYNTHETIC_FILTERS_REQUIRED')
                    except ValueError:
                        events.append({'event': 'plan_rejected', 'reason': 'invalid_search_arguments',
                                       'null_rule_id': type(arguments) is dict and 'rule_id' in arguments and arguments['rule_id'] is None,
                                       'extra_filter_fields': type(arguments) is dict and type(arguments.get('filters')) is dict and
                                       bool(set(arguments['filters'])-{'document_id','adventure_group','source_type','version'})})
                        raise
                    if arguments.get('rule_id') and not any(r.get('rule_id') == arguments['rule_id'] for r in self.ledger.seen.values()):
                        return finish('unseen_rule_id')
                    # Boundary uses this version's strict validation, not HW2's tool envelope.
                    def validator(name, direction, value):
                        return validate_request(value) if direction == 'input' else self.validate_output(value)
                    boundary.validators = {'search_adventure': validator}
                    async def invoke(timeout, attempt):
                        self.search.native.timeout = timeout
                        return await asyncio.to_thread(timed, lambda: self.search.search_adventure(arguments), timeout)
                    outcome = asyncio.run(boundary.call('search_adventure', arguments, invoke))
                    events.append({'event': 'tool', 'tool': 'search_adventure', 'scope': self.search.campaign,
                                   'followup': turn == 1, 'sibling_lookup': arguments.get('rule_id'),
                                   'outcome': outcome.summary(), 'trace': list(boundary.events)})
                    messages.append({'role': 'assistant', 'content': '', 'tool_calls': [
                        {'function': {'name': 'search_adventure', 'arguments': model_arguments}}]})
                    if outcome.data:
                        self.ledger.ingest(outcome.data)
                        messages.append({'role': 'tool', 'tool_name': 'search_adventure', 'content': encode(outcome.data).decode('utf-8')})
                    else:
                        messages.append({'role': 'tool', 'tool_name': 'search_adventure', 'content': outcome.model_text})
                    if outcome.stop:
                        return finish('tool_budget')
                    continue
                selection = decode(message.get('content', ''))
                if type(selection) is not dict or set(selection) != {'action', 'rule_id', 'clue_id'}:
                    return finish('invalid_selection')
                if selection['action'] in ('abstain', 'clarify'):
                    return finish(selection['action'])
                if selection['action'] == 'clue' and selection['rule_id'] is None:
                    return finish('answer', self.ledger.resolve_clue(selection['clue_id']))
                if selection['action'] != 'resolve':
                    return finish('invalid_selection')
                result = self.ledger.resolve(selection['rule_id'], as_of, selection['clue_id'])
                for citation in result['citations']:
                    self.ledger.revalidate(citation)
                return finish(result['status'], result)
            return finish('turn_limit')
        except (ValueError, KeyError, TypeError, TimeoutError, ModelError):
            return finish('evidence_or_plan_rejected')

    def validate_output(self, value):
        from hw3.contracts import check
        check(value, json.loads((ROOT/'prompts/hw3/tools/v4_1/search_adventure.output.schema.json').read_text()))
        if value.get('status') == 'error':
            from hw3.contracts import validate
            return validate('search_adventure', 'output', value)
        expected = {'contract_version', 'status', 'results', 'scope', 'generation', 'published_error',
                    'overlay_index', 'version_lookup', 'complete_rule_id'}
        if (set(value) != expected or value['contract_version'] != '4.1.0' or value['status'] != 'ok'
                or len(encode(value)) > 131072 or len(value['results']) > 8
                or value['scope'] != self.search.campaign or value['generation'] != self.search.generation):
            raise ValueError('INVALID_OUTPUT')
        if value['overlay_index'] != self.search.index.fingerprint:
            raise ValueError('INDEX_CHANGED')
        if value['complete_rule_id'] is not None:
            expected_siblings = {r['document_id'] for r in self.search.index._documents
                                 if r['scope'] == self.search.campaign and r['rule_id'] == value['complete_rule_id']}
            actual_siblings = {r['document_id'] for r in value['results'] if r['kind'] == 'synthetic_overlay'
                               and r['rule_id'] == value['complete_rule_id']}
            if expected_siblings != actual_siblings:
                raise ValueError('INCOMPLETE_REVISION_LOOKUP')
        ids = set()
        for row in value['results']:
            if row['evidence_id'] in ids:
                raise ValueError('DUPLICATE_EVIDENCE')
            ids.add(row['evidence_id'])
            if row['scope'] != self.search.campaign:
                raise ValueError('SCOPE_CHANGED')
            if row['kind'] == 'synthetic_overlay':
                originals = {r['document_id']: self.search.index.evidence(r, self.search.campaign)
                             for r in self.search.index._documents if r['scope'] == self.search.campaign}
                if originals.get(row['document_id']) != row:
                    raise ValueError('INVALID_OVERLAY')
            elif row['kind'] != 'published_hw2' or set(row) != {'evidence_id', 'kind', 'scope', 'document_id', 'title', 'locator', 'spans', 'edition'}:
                raise ValueError('INVALID_PUBLISHED_EVIDENCE')
            else:
                from hw3.contracts import validate
                if not row['evidence_id'].startswith('published:') or len(row['spans']) != 1:
                    raise ValueError('INVALID_PUBLISHED_EVIDENCE')
                validate('search_adventure', 'output', {'contract_version': '1.0.0', 'status': 'ok',
                    'index_id': '0'*64, 'results': [{'chunk_id': row['evidence_id'][10:],
                    'document_id': row['document_id'], 'title': row['title'], 'version': row['edition'],
                    'locator': row['locator'], 'excerpt': row['spans'][0], 'excerpt_truncated': False}]})
        return value


def main():
    import argparse
    from hw3.model import OllamaAdapter
    from hw3.search_adventure import SearchAdventure
    from hw3.overlay_rag import OverlaySearch
    parser = argparse.ArgumentParser()
    parser.add_argument('request')
    parser.add_argument('--campaign', choices=['A', 'B'], required=True)
    parser.add_argument('--as-of')
    parser.add_argument('--model', default=DEFAULT_LOCAL_MODEL)
    args = parser.parse_args()
    model = OllamaAdapter(args.model)
    model.inspect()
    with SearchAdventure() as native:
        outcome = OverlayAgent(model, OverlaySearch(native, args.campaign)).run(args.request, as_of=args.as_of)
    print(outcome['answer'])
    print('stop_reason='+outcome['stop_reason'])


if __name__ == '__main__':
    main()

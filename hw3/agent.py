from dataclasses import dataclass
import json
import hashlib
import math
import re
import queue
import threading
import time
import uuid
import asyncio

from hw3 import DEFAULT_LOCAL_MODEL
from hw3.contracts import ROOT, decode, encode, validate
from hw3.model import ModelError, OllamaAdapter
from hw3.packing import pack_result
from hw3.search_adventure import SearchAdventure
from hw3.failure_boundary import FailureBoundary, RunBudget, Category


@dataclass(frozen=True)
class Limits:
    model_turns: int = 6
    tool_attempts: int = 6
    token_ceiling: int = 65536
    output_tokens: int = 768
    context_tokens: int = 32768
    model_timeout: float = 90
    tool_timeout: float = 30
    deadline: float = 180
    model_retries: int = 1
    output_chars: int = 4000
    final_output_tokens: int = 0
    final_model_timeout: float = 0
    tool_retries: int = 1
    tool_backoff: float = 0.1

    def __post_init__(self):
        for key, value in vars(self).items():
            if type(value) not in (int, float) or not math.isfinite(value) or value < (0 if key in ('model_retries', 'final_output_tokens', 'final_model_timeout', 'tool_retries', 'tool_backoff') else 1):
                raise ValueError('Invalid limits')
        for key in ('model_turns', 'tool_attempts', 'token_ceiling', 'output_tokens',
                    'context_tokens', 'model_retries', 'output_chars', 'final_output_tokens', 'tool_retries'):
            if type(getattr(self, key)) is not int:
                raise ValueError('Integer limit required')
        if self.output_chars < 256 or self.output_chars > 16000:
            raise ValueError('Output chars must be 256..16000')
        if self.tool_retries > 5 or self.tool_backoff > 5:
            raise ValueError('Tool retry/backoff limit exceeded')


def native_tools(prompt_version='v1'):
    if prompt_version not in ('v1', 'v2'):
        raise ValueError('Unknown prompt version')
    return [{'type': 'function', 'function': {
        'name': 'search_adventure',
        'description': (ROOT / f'prompts/hw3/search_native_{prompt_version}.txt').read_text(encoding='utf-8'),
        'parameters': json.loads((ROOT / 'prompts/hw3/tools/v1/search_adventure.input.schema.json').read_text())}}]


def timed(function, timeout):
    if timeout <= 0:
        raise TimeoutError('deadline')
    mailbox = queue.Queue(maxsize=1)
    def invoke():
        try:
            mailbox.put((True, function()))
        except Exception as error:
            mailbox.put((False, error))
    threading.Thread(target=invoke, daemon=True).start()
    try:
        ok, value = mailbox.get(timeout=timeout)
    except queue.Empty as error:
        raise TimeoutError('deadline') from error
    if not ok:
        raise value
    return value


def locator(hit):
    loc = hit['locator']
    parts = ', '.join(dict.fromkeys(s['anchor'] or s['section'] for s in loc['sections']))
    return f"{loc['source_path']} {parts} pages={loc['pages']} version={hit['version']}"


class Agent:
    def __init__(self, model, search, limits=Limits(), clock=time.monotonic, prompt_version='v1', feedback='full'):
        if feedback not in ('full', 'compact_v1'):
            raise ValueError('Unknown feedback view')
        self.feedback = feedback
        if prompt_version not in ('v1', 'v2'):
            raise ValueError('Unknown prompt version')
        self.prompt_version = prompt_version
        self.model, self.search, self.limits, self.clock = model, search, limits, clock

    def run(self, request, log_path=None):
        if not isinstance(request, str) or not request.strip() or len(request.encode('utf-8')) > 8000:
            raise ValueError('Request must be 1..8000 UTF-8 bytes')
        limits = self.limits
        started = self.clock(); end = started + limits.deadline
        run_id = uuid.uuid4().hex
        events, evidence = [], {}
        visible_evidence = set()
        attempts = spent = retries = 0
        tool_budget = RunBudget(end, max_attempts=limits.tool_attempts, clock=self.clock)
        boundary = FailureBoundary(tool_budget, per_call=limits.tool_timeout, retries=limits.tool_retries,
                                   backoff=limits.tool_backoff)
        tools = native_tools(self.prompt_version)
        prompt_path = ROOT / f'prompts/hw3/agent_{self.prompt_version}.txt'
        messages = [{'role': 'system', 'content': prompt_path.read_text(encoding='utf-8')},
                    {'role': 'user', 'content': request}]

        def emit(kind, **fields):
            events.append({'run_id': run_id, 'event': kind,
                           'elapsed_s': round(self.clock() - started, 4),
                           'model': dict(self.model.identity), **fields})

        def finish(reason, final=None):
            if final is None:
                final = 'Роботу зупинено. Знайдені фрагменти джерел:\n' if evidence else 'Підтверджених відомостей не отримано.\n'
                tail = '\nНевідомо: чи достатньо цих даних для повної відповіді; перевірку не завершено.'
                for hit in evidence.values():
                    citation = f"[{hit['chunk_id']}] {locator(hit)}"
                    part = f"\n«{hit['excerpt'][:600]}»\n{citation}\n"
                    if len(final) + len(part) + len(tail) <= limits.output_chars:
                        final += part
                final += tail
            emit('stop', stop_reason=reason, tool_attempts=attempts, charged_tokens=spent,
                 evidence_ids=list(evidence), prompt_version=self.prompt_version,
                 feedback=self.feedback,
                 prompt_sha256=hashlib.sha256(prompt_path.read_bytes()).hexdigest(),
                 tools_sha256=hashlib.sha256(encode(tools)).hexdigest(), limits=vars(limits))
            result = {'run_id': run_id, 'answer': final[:limits.output_chars], 'stop_reason': reason,
                      'events': events, 'evidence_ids': list(evidence)}
            if log_path is not None:
                log_path.parent.mkdir(parents=True, exist_ok=True)
                with log_path.open('x', encoding='utf-8') as stream:
                    for event in events:
                        stream.write(json.dumps(event, ensure_ascii=False) + '\n')
            return result

        for turn in range(1, limits.model_turns + 1):
            remaining = end - self.clock()
            if remaining <= 0:
                return finish('overall_deadline')
            # UTF-8 bytes + template allowance is a conservative estimate, not measured tokens.
            estimate = len(encode({'messages': messages, 'tools': tools})) + 4096
            output_cap = (limits.final_output_tokens or limits.output_tokens) if attempts else limits.output_tokens
            model_timeout = (limits.final_model_timeout or limits.model_timeout) if attempts else limits.model_timeout
            reserve = estimate + output_cap
            if reserve > limits.context_tokens:
                return finish('context_budget')
            if spent + reserve > limits.token_ceiling:
                return finish('token_budget')
            spent += reserve  # Failed requests and retries keep their full reservation.
            before = self.clock()
            try:
                timeout = min(remaining, model_timeout)
                response = timed(lambda: self.model.chat(messages, tools, output_cap,
                                                        limits.context_tokens, timeout), timeout)
            except (TimeoutError, ModelError, OSError, ValueError, TypeError) as error:
                reason = 'model_timeout' if isinstance(error, TimeoutError) else 'model_error'
                emit('turn', turn=turn, outcome=reason, duration_s=round(self.clock()-before, 4),
                     charged_tokens=reserve, usage_kind='reserved_estimate')
                if self.clock() >= end:
                    return finish('overall_deadline')
                if retries >= limits.model_retries:
                    return finish(reason)
                retries += 1
                continue
            if not isinstance(response, dict):
                return finish('invalid_model_response')
            usage = {k: response[k] for k in ('prompt_eval_count', 'eval_count')
                     if type(response.get(k)) is int and response[k] >= 0}
            actual = sum(usage.values())
            spent += max(0, actual - reserve)
            emit('turn', turn=turn, outcome='received', duration_s=round(self.clock()-before, 4),
                 usage=usage, usage_kind='measured' if len(usage) == 2 else 'estimate',
                 reserved_input_estimate=estimate, reserved_output=output_cap, charged_tokens=max(actual, reserve))
            if self.clock() >= end:
                return finish('overall_deadline')
            if spent > limits.token_ceiling:
                return finish('token_budget')
            if usage.get('eval_count', 0) > output_cap or response.get('done_reason') == 'length':
                return finish('model_output_limit')
            message = response.get('message', {})
            if not isinstance(message, dict) or message.get('role') != 'assistant':
                return finish('invalid_model_response')
            calls = message.get('tool_calls', [])
            if not isinstance(calls, list) or len(calls) > 32:
                return finish('invalid_tool_calls')
            if calls:
                # Keep native calls, discard model content/reasoning on tool turns.
                clean_calls = []
                for call in calls:
                    f = call.get('function') if isinstance(call, dict) else None
                    if not isinstance(f, dict) or not isinstance(f.get('name'), str) or not isinstance(f.get('arguments'), dict):
                        return finish('invalid_tool_calls')
                    clean_calls.append({'function': {'name': f['name'], 'arguments': f['arguments']}})
                if len(encode(clean_calls)) > 32768:
                    return finish('invalid_tool_calls')
                messages.append({'role': 'assistant', 'content': '', 'tool_calls': clean_calls})
                for position, call in enumerate(clean_calls):
                    if attempts >= limits.tool_attempts:
                        return finish('tool_attempt_budget')
                    if self.clock() >= end:
                        return finish('overall_deadline')
                    call_id = f't{turn}-c{position+1}'
                    name = call['function']['name']
                    args = call['function']['arguments']
                    before = self.clock()
                    trace_start = len(boundary.events)
                    outcome = None
                    if name != 'search_adventure':
                        tool_budget.attempts += 1
                        attempts = tool_budget.attempts
                        result = {'status': 'error', 'error': {'code': 'TOOL_DISABLED'}}
                    else:
                        async def invoke(timeout, attempt):
                            return await asyncio.to_thread(timed, lambda: self.search(args, timeout), timeout)
                        outcome = asyncio.run(boundary.call(name, args, invoke))
                        attempts = tool_budget.attempts
                        result = outcome.data or {'status': 'error', 'error': {
                            'code': 'TOOL_TIMEOUT' if outcome.category == Category.TIMEOUT else outcome.category.value}}
                        if outcome.data is not None:
                            for hit in result['results']:
                                evidence[hit['chunk_id']] = hit
                    ids = [h['chunk_id'] for h in result.get('results', [])] if result.get('status') == 'ok' else []
                    view = pack_result(result) if self.feedback == 'compact_v1' and result.get('status') == 'ok' else result
                    visible_evidence.update(h['chunk_id'] for h in view.get('results', []))
                    emit('tool', turn=turn, tool=name if name == 'search_adventure' else 'disabled',
                         call_id=call_id, attempt_id=f'a{attempts}', duration_s=round(self.clock()-before, 4),
                         outcome='ok' if result.get('status') == 'ok' else result['error']['code'], evidence_ids=ids,
                         feedback=self.feedback, full_bytes=len(encode(result)), view_bytes=len(encode(view)),
                         boundary_trace=boundary.events[trace_start:],
                         omitted_chunk_ids=view.get('omitted_chunk_ids', []))
                    if self.clock() >= end:
                        return finish('overall_deadline')
                    if outcome and outcome.stop:
                        return finish('tool_attempt_budget' if attempts >= limits.tool_attempts else 'overall_deadline')
                    messages.append({'role': 'tool', 'tool_name': name,
                                     'content': outcome.model_text if outcome and outcome.category else encode(view).decode('utf-8')})
                continue
            try:
                content = message.get('content', '')
                if not isinstance(content, str) or len(content) > 16000:
                    raise ValueError('Output too long')
                final = decode(content)
                if not isinstance(final, dict) or set(final) != {'action', 'answer', 'citations'}:
                    raise ValueError('Invalid final')
                if final['action'] not in ('answer', 'clarify', 'abstain') or not isinstance(final['answer'], str):
                    raise ValueError('Invalid action')
                if not 1 <= len(final['answer']) <= min(3000, limits.output_chars):
                    raise ValueError('Invalid length')
                if not isinstance(final['citations'], list) or len(final['citations']) > 5:
                    raise ValueError('Invalid citations')
                if any(not isinstance(c, str) or c not in visible_evidence for c in final['citations']):
                    raise ValueError('Unknown citation')
                if attempts and final['action'] == 'answer' and not final['citations']:
                    return finish('unsupported_answer')
                if re.search(r'<\s*/?\s*(think|analysis)', final['answer'], re.I):
                    raise ValueError('Reasoning markers')
                suffix = ''.join(f'\n[{c}] {locator(evidence[c])}' for c in final['citations'])
                if len(final['answer'] + suffix) > limits.output_chars:
                    return finish('final_output_limit')
                return finish(final['action'], final['answer'] + suffix)
            except (ValueError, TypeError, KeyError):
                return finish('invalid_final')
        return finish('model_turn_budget')


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('request')
    parser.add_argument('--model', default=DEFAULT_LOCAL_MODEL)
    parser.add_argument('--thinking', choices=('default', 'off', 'on'), default='default')
    parser.add_argument('--prompt-version', choices=('v1', 'v2'), default='v1')
    parser.add_argument('--feedback', choices=('full', 'compact_v1'), default='full')
    for name, value in vars(Limits()).items():
        parser.add_argument('--' + name.replace('_', '-'), type=type(value), default=value)
    args = parser.parse_args()
    limits = Limits(**{k: getattr(args, k) for k in vars(Limits())})
    adapter = OllamaAdapter(args.model, think={'default': None, 'off': False, 'on': True}[args.thinking])
    adapter.inspect()
    with SearchAdventure() as search:
        def dispatch(arguments, timeout):
            search.timeout = timeout
            return search.search_adventure(arguments)
        result = Agent(adapter, dispatch, limits, prompt_version=args.prompt_version, feedback=args.feedback).run(
            args.request, ROOT / f'hw3/runtime/events/{uuid.uuid4().hex}.jsonl')
    print(result['answer'])
    print('stop_reason=' + result['stop_reason'])


if __name__ == '__main__':
    main()

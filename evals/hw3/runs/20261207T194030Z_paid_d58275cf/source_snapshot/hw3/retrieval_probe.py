import hashlib
import argparse
import json
import re
import time
import uuid

from hw3.agent import native_tools, timed
from hw3.contracts import ROOT, encode, validate
from hw3.model import OllamaAdapter
from hw3.packing import pack_result
from hw3.search_adventure import SearchAdventure


def run(adapter, search, config, feedback='full', final_output_tokens=1024, final_timeout=75):
    if feedback not in ('full', 'compact_v1'):
        raise ValueError('Unknown feedback view')
    if type(final_output_tokens) is not int or not 1 <= final_output_tokens <= 2048:
        raise ValueError('Final output must be 1..2048 tokens')
    if type(final_timeout) not in (int, float) or not 1 <= final_timeout <= 150:
        raise ValueError('Final timeout must be 1..150 seconds')
    deadline = 75 + 30 + final_timeout
    tools = native_tools('v2')  # Unchanged production input schema, not a simplified schema.
    messages = [{'role': 'system', 'content': config['system']},
                {'role': 'user', 'content': config['user']}]
    started = time.monotonic()
    report = {'status': 'failed', 'events': [], 'native_call_validated': False,
              'tool_result_validated': False, 'result_fed_back': False,
              'profile': {'context_tokens': 4096, 'output_tokens_per_turn': 1024,
                          'final_output_tokens': final_output_tokens, 'feedback': feedback,
                          'max_model_calls': 2, 'max_tool_attempts': 1, 'retries': 0,
                          'model_timeout_s': 75, 'final_timeout_s': final_timeout,
                          'tool_timeout_s': 30, 'deadline_s': deadline},
              'tools_sha256': hashlib.sha256(encode(tools)).hexdigest()}
    result = None
    for turn in (1, 2):
        remaining = deadline - (time.monotonic() - started)
        if remaining <= 0:
            report['stop_reason'] = 'overall_deadline'
            break
        before = time.monotonic()
        try:
            timeout = min(75 if turn == 1 else final_timeout, remaining)
            output_tokens = 1024 if turn == 1 else final_output_tokens
            if turn == 2:
                report['result_fed_back'] = True
            response = timed(lambda: adapter.chat(messages, tools, output_tokens, 4096, timeout), timeout)
        except Exception as error:
            report['stop_reason'] = 'model_timeout' if isinstance(error, TimeoutError) else 'model_error'
            report['events'].append({'turn': turn, 'outcome': report['stop_reason'],
                                     'duration_s': round(time.monotonic()-before, 3)})
            break
        message = response.get('message', {})
        calls = message.get('tool_calls', [])
        content = message.get('content', '')
        report['events'].append({'turn': turn, 'duration_s': round(time.monotonic()-before, 3),
                                 'done_reason': response.get('done_reason'),
                                 'native_call_count': len(calls) if isinstance(calls, list) else None,
                                 'content_chars': len(content) if isinstance(content, str) else None,
                                 'usage': {k: response[k] for k in ('prompt_eval_count', 'eval_count') if k in response}})
        if response.get('done_reason') == 'length':
            report['stop_reason'] = 'model_output_limit'
            break
        if turn == 1:
            try:
                if not isinstance(calls, list) or len(calls) != 1:
                    raise ValueError('Expected one native call')
                function = calls[0]['function']
                if function['name'] != 'search_adventure':
                    raise ValueError('Wrong tool')
                arguments = validate('search_adventure', 'input', function['arguments'])
                if arguments != config['expected_arguments']:
                    raise ValueError('Requested scope/query changed')
            except (ValueError, KeyError, TypeError):
                report['stop_reason'] = 'invalid_native_call_or_scope'
                break
            report['native_call_validated'] = True
            report['validated_arguments'] = arguments
            before = time.monotonic()
            try:
                timeout = min(30, deadline - (time.monotonic()-started))
                result = timed(lambda: search(arguments, timeout), timeout)
                validate('search_adventure', 'output', result)
            except Exception:
                report['stop_reason'] = 'tool_error'
                break
            report['events'].append({'tool': 'search_adventure', 'call_id': 't1-c1', 'attempt_id': 'a1',
                                     'duration_s': round(time.monotonic()-before, 3), 'outcome': result['status'],
                                     'evidence_ids': [h['chunk_id'] for h in result.get('results', [])]})
            report['tool_result_validated'] = True
            # Explicit public development probe only; normal runtime still logs IDs only.
            report['tool_result'] = result
            view = pack_result(result) if feedback == 'compact_v1' else result
            report['model_tool_result'] = view
            report['packing'] = {'full_bytes': len(encode(result)), 'view_bytes': len(encode(view)),
                                 'omitted_chunk_ids': view.get('omitted_chunk_ids', []),
                                 'policy': feedback}
            messages.extend([{'role': 'assistant', 'content': '', 'tool_calls': [{'function': function}]},
                             {'role': 'tool', 'tool_name': 'search_adventure',
                              'content': encode(view).decode('utf-8')}])
        else:
            ids = [h['chunk_id'] for h in view.get('results', [])]
            cited = [key for key in ids if isinstance(content, str) and key in content]
            if (not calls and isinstance(content, str) and 0 < len(content) <= 2000 and cited
                    and re.search('[А-Яа-яІіЇїЄєҐґ]', content)
                    and not re.search(r'<\s*/?\s*(think|analysis)', content, re.I)):
                report.update(status='passed', stop_reason='cited_roundtrip', final_answer=content,
                              cited_evidence_ids=cited,
                              semantic_review='pending source inspection; citation membership is not entailment')
            else:
                report['stop_reason'] = 'invalid_final_or_citation'
    report['elapsed_s'] = round(time.monotonic()-started, 3)
    return report


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--feedback', choices=('full', 'compact_v1'), default='full')
    parser.add_argument('--final-output-tokens', type=int, default=1024)
    parser.add_argument('--final-timeout', type=float, default=75)
    args = parser.parse_args()
    adapter = OllamaAdapter('qwen3:4b')
    identity = adapter.inspect()
    version = adapter.request('/api/version')['version']
    config_path = ROOT / 'prompts/hw3/retrieval_probe_v1.json'
    config = json.loads(config_path.read_text(encoding='utf-8'))
    with SearchAdventure() as search:
        def dispatch(arguments, timeout):
            search.timeout = timeout
            return search.search_adventure(arguments)
        report = run(adapter, dispatch, config, args.feedback, args.final_output_tokens, args.final_timeout)
    report.update(model=identity, ollama_version=version, prompt_version=config['version'],
                  prompt_sha256=hashlib.sha256(config_path.read_bytes()).hexdigest(),
                  limitation='Constrained public retrieval probe; not autonomous planning or full agent evaluation.')
    target = ROOT / f'docs/hw3/evidence/retrieval_probe_20261205_{uuid.uuid4().hex[:8]}.json'
    with target.open('x', encoding='utf-8') as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
        stream.write('\n')
    print(json.dumps({'path': str(target), 'status': report['status'], 'stop_reason': report['stop_reason']}))
    raise SystemExit(0 if report['status'] == 'passed' else 1)


if __name__ == '__main__':
    main()

import argparse
import hashlib
import json
import time
import uuid

from hw3 import DEFAULT_LOCAL_MODEL
from hw3.contracts import ROOT, check, encode
from hw3.model import ModelError, OllamaAdapter


def run(adapter, config, timeout=75, deadline=150):
    messages = [{'role': 'system', 'content': config['system']},
                {'role': 'user', 'content': config['user']}]
    events = []
    started = time.monotonic()
    record = {'status': 'failed', 'native_call_observed': False, 'tool_result_validated': False,
              'result_fed_back': False, 'final_value_verified': False, 'events': events,
              'profile': {'context_tokens': 4096, 'output_tokens_per_turn': 1024,
                          'max_model_calls': 2, 'timeout_per_call_s': timeout, 'deadline_s': deadline}}
    expected = None
    for turn in (1, 2):
        remaining = deadline - (time.monotonic() - started)
        if remaining <= 0:
            record['stop_reason'] = 'overall_deadline'
            break
        before = time.monotonic()
        try:
            if turn == 2:
                record['result_fed_back'] = True
            response = adapter.chat(messages, [config['tool']], 1024, 4096, min(timeout, remaining))
        except (TimeoutError, ModelError, OSError, ValueError):
            record['stop_reason'] = 'model_timeout_or_error'
            events.append({'turn': turn, 'duration_s': round(time.monotonic()-before, 3),
                           'outcome': record['stop_reason'], 'usage_kind': 'unknown'})
            break
        message = response.get('message', {})
        calls = message.get('tool_calls', [])
        content = message.get('content', '')
        events.append({'turn': turn, 'duration_s': round(time.monotonic()-before, 3),
                       'done_reason': response.get('done_reason'),
                       'native_call_count': len(calls) if isinstance(calls, list) else None,
                       'content_chars': len(content) if isinstance(content, str) else None,
                       'usage': {k: response[k] for k in ('prompt_eval_count', 'eval_count') if k in response}})
        if response.get('done_reason') == 'length':
            record['stop_reason'] = 'model_output_limit'
            break
        if turn == 1:
            try:
                if not isinstance(calls, list) or len(calls) != 1:
                    raise ValueError('Expected one native call')
                function = calls[0]['function']
                if function['name'] != 'get_probe_value':
                    raise ValueError('Unexpected tool')
                check(function['arguments'], config['tool']['function']['parameters'])
            except (ValueError, KeyError, TypeError):
                record['stop_reason'] = 'missing_or_invalid_native_call'
                break
            record['native_call_observed'] = True
            # Synthetic read-only fixture, not a scripted model adapter or adventure fact.
            value = uuid.uuid4().hex[:16]
            tool_result = {'key': 'alpha', 'value': value}
            check(tool_result, config['result_schema'])
            expected = 'Код: ' + value
            record['tool_result_validated'] = True
            record['validated_arguments'] = function['arguments']
            record['synthetic_tool_result'] = tool_result
            messages.extend([
                {'role': 'assistant', 'content': '', 'tool_calls': [{'function': function}]},
                {'role': 'tool', 'tool_name': 'get_probe_value', 'content': encode(tool_result).decode('utf-8')}])
        else:
            if not calls and isinstance(content, str) and content.strip() == expected:
                record.update(status='passed', stop_reason='verified_roundtrip', final_value_verified=True,
                              final_answer=content.strip())
            else:
                record['stop_reason'] = 'final_value_mismatch'
    record['elapsed_s'] = round(time.monotonic()-started, 3)
    return record


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--model', default=DEFAULT_LOCAL_MODEL)
    args = parser.parse_args()
    adapter = OllamaAdapter(args.model)
    identity = adapter.inspect()
    metadata = adapter.request('/api/show', {'model': args.model})
    template = metadata.get('template', '')
    config_path = ROOT / 'prompts/hw3/native_probe_v1.json'
    config = json.loads(config_path.read_text(encoding='utf-8'))
    record = run(adapter, config)
    record.update(model=identity, ollama_version=adapter.request('/api/version')['version'],
                  capabilities=metadata.get('capabilities'), thinking=metadata.get('thinking'),
                  template_sha256=hashlib.sha256(template.encode('utf-8')).hexdigest(),
                  template=template, prompt_sha256=hashlib.sha256(config_path.read_bytes()).hexdigest(),
                  probe_version=config['version'],
                  limitation='Synthetic tool protocol only; not HW2 retrieval or full agent evaluation.')
    target = ROOT / f'docs/hw3/evidence/native_probe_20261205_{uuid.uuid4().hex[:8]}.json'
    with target.open('x', encoding='utf-8') as stream:
        json.dump(record, stream, ensure_ascii=False, indent=2)
        stream.write('\n')
    print(json.dumps({'path': str(target), 'status': record['status'], 'stop_reason': record['stop_reason']}, ensure_ascii=True))
    raise SystemExit(0 if record['status'] == 'passed' else 1)


if __name__ == '__main__':
    main()

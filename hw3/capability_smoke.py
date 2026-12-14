import json
import argparse
import uuid

from hw3 import DEFAULT_LOCAL_MODEL
from hw3.agent import Agent, Limits
from hw3.contracts import ROOT
from hw3.model import OllamaAdapter
from hw3.search_adventure import SearchAdventure


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--model', default=DEFAULT_LOCAL_MODEL)
    parser.add_argument('--thinking', choices=('default', 'off', 'on'), default='default')
    parser.add_argument('--prompt-version', choices=('v1', 'v2'), default='v1')
    parser.add_argument('--feedback', choices=('full', 'compact_v1'), default='full')
    defaults = Limits(deadline=240, model_timeout=100)
    for name, value in vars(defaults).items():
        parser.add_argument('--' + name.replace('_', '-'), type=type(value), default=value)
    args = parser.parse_args()
    limits = Limits(**{name: getattr(args, name) for name in vars(defaults)})
    adapter = OllamaAdapter(args.model, think={'default': None, 'off': False, 'on': True}[args.thinking])
    identity = adapter.inspect()
    version = adapter.request('/api/version')['version']
    with SearchAdventure() as search:
        def dispatch(arguments, timeout):
            search.timeout = timeout
            return search.search_adventure(arguments)
        result = Agent(adapter, dispatch, limits, prompt_version=args.prompt_version, feedback=args.feedback).run(
            'Перевір локальне джерело через search_adventure: що означає квадратна позначка '
            'в книзі Nell Vey? Використай document_id=dm_redwater_nell_vey. '
            'Після отримання результату дай коротку відповідь українською з citation chunk ID.')
    calls = [e for e in result['events'] if e['event'] == 'tool' and e['outcome'] == 'ok']
    cited = [key for key in result['evidence_ids'] if f'[{key}]' in result['answer']]
    passed = bool(calls and result['stop_reason'] == 'answer' and cited)
    fed_back = any(e['event'] == 'turn' and e['turn'] > calls[0]['turn'] for e in result['events']) if calls else False
    record = {'model': identity, 'ollama_version': version, 'thinking': args.thinking,
              'prompt_version': args.prompt_version,
              'feedback': args.feedback,
              'limits': vars(limits), 'cited_evidence_ids': cited,
              'status': 'passed' if passed else 'failed',
              'native_tool_result_roundtrip': passed, 'native_call_observed': bool(calls),
              'validated_result_fed_back': fed_back, 'final_answer_accepted': result['stop_reason'] == 'answer',
              'stop_reason': result['stop_reason'],
              'answer': result['answer'], 'events': result['events'],
              'limitation': 'One local capability probe; not benchmark quality or general tool reliability.'}
    target = ROOT / f'docs/hw3/evidence/capability_20261205_{uuid.uuid4().hex[:8]}.json'
    with target.open('x', encoding='utf-8') as stream:
        json.dump(record, stream, ensure_ascii=False, indent=2)
        stream.write('\n')
    print(json.dumps({'path': str(target), 'model': identity, 'status': record['status'],
                      'stop_reason': result['stop_reason']}, ensure_ascii=True))
    raise SystemExit(0 if passed else 1)


if __name__ == '__main__':
    main()

"""Commands: coverage, score, run (explicit local model), offline (no model)."""
import argparse
import asyncio
import hashlib
import json
from pathlib import Path
import sys
import unittest

from hw3 import DEFAULT_LOCAL_MODEL

HERE = Path(__file__).parent
ROOT = HERE.parents[1]


def load(path):
    return json.loads(path.read_text(encoding='utf-8'))


def verify_sources():
    for path, expected in load(HERE/'gold/v1/sources.json').items():
        if hashlib.sha256((ROOT/path).read_bytes()).hexdigest() != expected:
            raise ValueError('Source changed: '+path)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('command', choices=['coverage','score','run','offline'])
    parser.add_argument('--task', action='append')
    parser.add_argument('--model', default=DEFAULT_LOCAL_MODEL)
    parser.add_argument('--trace', type=Path)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--allow-unreviewed-fixtures', action='store_true')
    args = parser.parse_args()
    cases = load(HERE/'cases/v1/tasks.json')
    if args.task:
        unknown = set(args.task)-{c['id'] for c in cases}
        if unknown:
            parser.error('Unknown task IDs: '+str(sorted(unknown)))
        cases = [c for c in cases if c['id'] in args.task]
    verify_sources()
    if args.command == 'coverage':
        result = {'guide_rows': sorted({c['guide_row'] for c in cases}), 'variants': len(cases),
                  'tasks': [c['id'] for c in cases], 'fixture_review': load(HERE/'cases/v1/notebooks.json')['review_status'],
                  'behavioral_execution': 'not_run_by_coverage'}
    elif args.command == 'offline':
        suite = unittest.defaultTestLoader.discover(str(HERE/'tests'), pattern='test_*.py', top_level_dir=str(ROOT))
        checked = unittest.TextTestRunner(verbosity=2).run(suite)
        result = {'mode': 'offline_policy_and_process_tests', 'tests_run': checked.testsRun,
                  'failures': len(checked.failures), 'errors': len(checked.errors), 'passed': checked.wasSuccessful(),
                  'behavioral_model_runs': 0}
    else:
        from evals.hw3.scorer import score
        if args.command == 'score':
            if not args.trace:
                parser.error('--trace required')
            traces = load(args.trace)['traces']
        else:
            selected_review = load(HERE/'cases/v1/notebooks.json')['review_status']
            if any(c['initial_notes'] for c in cases) and selected_review != 'reviewed' and not args.allow_unreviewed_fixtures:
                parser.error('Notebook fixtures have no human review yet; review them or explicitly use --allow-unreviewed-fixtures for a draft run.')
            from hw3.model import OllamaAdapter
            from evals.hw3.behavior import run_case
            model = OllamaAdapter(args.model)
            model.inspect()
            async def run():
                traces = []
                for case in cases:
                    print('Running '+case['id'], file=sys.stderr, flush=True)
                    traces.append(await run_case(case, model))
                return traces
            traces = asyncio.run(run())
        gold = {r['id']: r for r in load(HERE/'gold/v1/expectations.json')}
        results = [score(t, gold[t['task_id']]) for t in traces]
        result = {'mode': args.command, 'traces': traces, 'results': results,
                  'passed': bool(results) and all(r['passed'] for r in results)}
    if args.output:
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with args.output.open('x', encoding='utf-8') as stream:
            json.dump(result, stream, ensure_ascii=False, indent=2)
            stream.write('\n')
    print(json.dumps({k:v for k,v in result.items() if k != 'traces'}, ensure_ascii=False, indent=2))
    return 0 if result.get('passed', True) else 1


if __name__ == '__main__':
    raise SystemExit(main())

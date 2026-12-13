"""Inventory saved HW3 scores; explicitly block rescore of sanitized traces."""
import json
from hw4.baseline import ROOT, sha
from evals.hw3.scorer import score
from evals.hw3.completion_audit import audit_outcome

RUNS = ('20261207T212440Z_paid_e9870d1f', '20261207T212852Z_paid_db051c12')


def main():
    reports = []
    for run_id in RUNS:
        directory = ROOT / 'evals/hw3/runs' / run_id
        summary = json.loads((directory / 'summary.json').read_text(encoding='utf-8'))
        versions = {}
        for version in ('v1', 'v2'):
            gold = {g['id']: g for g in json.loads((ROOT / f'evals/hw3/gold/{version}/expectations.json').read_text(encoding='utf-8'))}
            outcomes = []
            for original in summary['outcomes']:
                trace_path = directory / original['trace']
                trace = json.loads(trace_path.read_text(encoding='utf-8'))
                if trace.get('sanitized'):
                    saved = original if version == 'v1' else original['v2_reviewed']
                    result = {**saved, 'rescore_status': 'BLOCKED',
                              'reason': 'Sanitized trace omits private spans, queries and memory entities; saved pre-redaction score only.'}
                else:
                    result = audit_outcome({**score(trace, gold[original['task_id']]), 'metrics': dict(original['metrics'])}, trace, gold[original['task_id']])
                result.update(trace=str(trace_path.relative_to(ROOT)), trace_sha256=sha(trace_path))
                outcomes.append(result)
            versions[version] = {'passed': sum(o['passed'] for o in outcomes), 'total': len(outcomes),
                                 'red_cases': [o for o in outcomes if not o['passed']]}
        reports.append({'run': run_id, 'origin': 'archived_behavioral_saved_scores',
                        'summary_sha256': sha(directory / 'summary.json'), 'scores': versions})
    print(json.dumps(reports, ensure_ascii=False, indent=2))
    expected = [(16, 19), (19, 20)]
    return int(any((r['scores']['v1']['passed'], r['scores']['v2']['passed']) != e for r, e in zip(reports, expected)))


if __name__ == '__main__':
    raise SystemExit(main())

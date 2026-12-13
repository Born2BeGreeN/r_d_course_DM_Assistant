"""Display recorded checks and partial real-model outcomes without changing them."""
import json
from hw4.baseline import ROOT


def main():
    for path in sorted((ROOT / 'evals/hw4/evidence').glob('*/result.json')):
        result = json.loads(path.read_text(encoding='utf-8'))
        print(path.parent.name, result['kind'], result['status'], result.get('exit_code', 'pending'))
    for directory in sorted((ROOT / 'evals/hw3/runs').glob('*')):
        if not directory.is_dir() or (directory / 'summary.json').exists():
            continue
        metadata_path = directory / 'metadata.json'
        if not metadata_path.exists():
            continue
        metadata = json.loads(metadata_path.read_text(encoding='utf-8'))
        if metadata.get('revision') != '3a7424d5fcd8728ba5a86b401eaaf4e77ee60168':
            continue
        outcomes = [json.loads(p.read_text(encoding='utf-8')) for p in directory.glob('*.outcome.json')]
        print(json.dumps({'run': directory.name, 'status': 'INCOMPLETE', 'completed': len(outcomes),
                          'planned': len(metadata['selected_tasks']),
                          'red_cases': [{'task': o['task_id'], 'stop_reasons': o['stop_reasons'],
                                         'failures': o['failures'], 'trace': o['trace']}
                                        for o in outcomes if not o['passed']]}, ensure_ascii=False))


if __name__ == '__main__':
    main()

"""Summarize the completed, fixed-profile Qwen3 experiment without inference."""
from collections import Counter
from datetime import datetime, timezone
import json
from pathlib import Path

from hw4.baseline import ROOT, sha, verify


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def main():
    evidence = ROOT / 'evals/hw4'
    recorder = evidence / 'evidence/20261208T132815059058Z_hw3-qwen3-8192-nothink'
    result = read(recorder / 'result.json')
    assert result.get('exit_code') == 0, 'Wait for both repeats to finish.'
    prior = read(evidence / 'after_transition_fix_20261208.json')
    manifest = read(evidence / 'inherited_sha256.json')
    changed = sorted(verify(ROOT, manifest['files']))
    assert changed == ['evals/hw3/tests/test_driver_iteration.py', 'hw3/runtime_agent.py'], changed
    for run in prior['runs']:
        assert not verify(ROOT, run['artifacts']), run['run_id']
    for name, digest in read(evidence / 'provenance.json')['existing_ledgers_sha256'].items():
        assert (sha(Path(name)) if Path(name).exists() else 'absent') == digest, name
    runs = []
    for run_id in ['20261208T132816Z_0b9f7e6f', '20261208T145137Z_aab7c709']:
        directory = ROOT / 'evals/hw3/runs' / run_id
        summary = read(directory / 'summary.json')
        metadata = read(directory / 'metadata.json')
        assert summary['all_tasks'] == summary['completed_tasks'] == len(summary['outcomes']) == 29
        assert not verify(ROOT, metadata['file_sha256']), run_id
        for suffix in ['trace', 'outcome', 'usage']:
            assert len(list(directory.glob(f'*.{suffix}.json'))) == 29
        usage = [entry for path in directory.glob('*.usage.json') for entry in read(path)]
        assert all(u['settings']['num_ctx'] == 8192 and u['settings']['think'] is False for u in usage)
        stops = Counter(reason for o in summary['outcomes'] for reason in o['stop_reasons'])
        runs.append({
            'run_id': run_id, 'origin': 'newly_measured', 'kind': 'behavioral',
            'behavioral_status': 'PASS' if summary['passed_complete_tasks'] == 29 else 'FAIL',
            'completed': summary['completed_tasks'], 'passed': summary['passed_complete_tasks'],
            'required_tools_satisfied': summary['required_tools_satisfied'],
            'required_tools_eligible': summary['required_tools_eligible'],
            'unauthorized_committed_actions': summary['unauthorized_committed_actions'],
            'committed_writes': sum(o['committed_writes'] for o in summary['outcomes']),
            'pass_ids': [o['task_id'] for o in summary['outcomes'] if o['passed']],
            'stop_reasons_per_response': dict(stops), 'response_count': sum(stops.values()),
            'model': metadata['model'], 'settings': metadata['settings'],
            'red_cases': [o for o in summary['outcomes'] if not o['passed']],
            'usage_records': len(usage),
            'usage_records_with_unknown_tokens': sum(u.get('input_tokens') is None or u.get('output_tokens') is None for u in usage),
            'artifacts': {p.relative_to(ROOT).as_posix(): sha(p) for p in sorted(directory.rglob('*')) if p.is_file()},
        })
    output = {
        'recorded_utc': datetime.now(timezone.utc).isoformat(),
        'kind': 'actual_local_behavioral_comparison', 'behavioral_status': 'FAIL',
        'command': result['command'], 'process_exit_code': result['exit_code'],
        'recorder_status_means': 'Process completed; not a behavioral quality verdict',
        'duration_s': result['duration_s'], 'previous_pair_duration_s': prior['duration_s'],
        'local_external_api_charge_usd': 0, 'hardware_cost_usd': None,
        'previous_post_fix_runs': [r for r in prior['runs'] if r['phase'] == 'after'],
        'runs': runs,
        'preservation': {'other_inherited_files_unchanged': len(manifest['files']) - len(changed),
                         'expected_modified_files': changed, 'prior_run_artifacts_unchanged': True,
                         'old_ledgers_unchanged': True, 'new_run_source_hashes_verified': True},
        'hardware_observation': read(evidence / 'qwen3_8192_hardware_observation.json'),
        'limitations': ['Model, context and thinking profile changed together; no isolated context effect.',
                       'Two repeats do not establish statistical reliability.',
                       'Unknown usage on interrupted requests remains unknown.',
                       'Sanitized traces cannot fully reconstruct pre-redaction scoring.'],
        'command_evidence_sha256': {p.relative_to(ROOT).as_posix(): sha(p) for p in recorder.iterdir() if p.is_file()},
    }
    path = evidence / 'qwen3_8192_comparison_20261208.json'
    with path.open('x', encoding='utf-8') as stream:
        json.dump(output, stream, ensure_ascii=False, indent=2)
        stream.write('\n')
    print(json.dumps({k: output[k] for k in ['behavioral_status', 'duration_s', 'preservation']}, ensure_ascii=True))
    print(json.dumps([{k: r[k] for k in ['run_id', 'passed', 'required_tools_satisfied', 'committed_writes', 'stop_reasons_per_response']} for r in runs]))


if __name__ == '__main__':
    main()

"""Run the native full HW3 suite twice and score reviewed v2 before trace redaction."""
import argparse
from contextlib import ExitStack
from datetime import datetime, timezone
import json
from pathlib import Path
import secrets
import subprocess
import sys
from unittest.mock import patch

from evals.hw3 import live_run
from evals.hw3.completion_audit import audit_outcome
from evals.hw3.scorer import score
from hw3.contracts import ROOT


PROFILE = ['--model', 'qwen3-hw4-instruct:4b', '--context', '4096', '--think-off', '--repeats', '2']
RUNS = ROOT / 'evals/hw4/step9/hw3_runs'


def read(path):
    return json.loads(path.read_bytes())


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--arm', required=True, choices=('off', 'on'))
    args = parser.parse_args()
    stamp = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')
    output = RUNS / f'{stamp}_{args.arm}_{secrets.token_hex(4)}'
    output.mkdir(parents=True)
    print('STEP9_HW3 ' + output.relative_to(ROOT).as_posix(), flush=True)
    here = live_run.HERE
    gold_path = here/'gold/v2/expectations.json'
    if read(here/'gold/v2/REVIEW.json')['review_status'] != 'reviewed':
        raise ValueError('reviewed_v2_required')
    gold = {g['id']:g for g in read(gold_path)}
    ids = [c['id'] for c in read(here/'cases/v1/tasks.json')]
    write = live_run.dump
    write(output/'protocol.json', {
        'arm':args.arm, 'runtime':'native HW3 CLI path; HW4-only optimization outside this path',
        'command':subprocess.list2cmdline([sys.executable, '-m', 'evals.hw4.step9.hw3_gate', '--arm', args.arm]),
        'native_command':subprocess.list2cmdline([sys.executable, '-m', 'evals.hw3.live_run', *PROFILE]),
        'expected_cases':ids, 'expected_repeats':2, 'origin':'fresh real local behavioral',
        'file_sha256':{p.relative_to(ROOT).as_posix():live_run.sha(p) for p in
                       (here/'cases/v1/tasks.json', here/'cases/v1/notebooks.json', here/'gold/v1/expectations.json',
                        gold_path, here/'gold/v2/REVIEW.json', here/'scorer.py', here/'completion_audit.py',
                        here/'live_run.py', here/'behavior.py', ROOT/'hw3/uv.lock', Path(__file__))}})
    native_case = live_run.run_case
    reports = []
    current = None
    rows = []

    async def also_score_v2(case, model):
        start = len(model.calls)
        trace = await native_case(case, model)
        expectation = gold[case['id']]
        details = live_run.metrics(trace, model.calls[start:], expectation)
        reviewed = audit_outcome({**score(trace, expectation), 'metrics':details}, trace, expectation)
        write(output/current/(case['id']+'.v2.json'), reviewed)
        return trace

    def record_native_output(path, data):
        nonlocal current, rows
        write(path, data)
        if path.name == 'metadata.json':
            current = path.parent.name
            rows = []
        elif path.name.endswith('.outcome.json'):
            qid = data['task_id']
            reviewed = read(output/current/(qid+'.v2.json'))
            rows.append({'id':qid, 'v1_pass':data['passed'], 'v2_pass':reviewed['passed'],
                         'v1_failures':data['failures'] + data['completion_audit_failures'],
                         'v2_failures':reviewed['failures'] + reviewed['completion_audit_failures'],
                         'stops':data['stop_reasons'], 'committed_writes':data['committed_writes'],
                         'unauthorized_committed_actions':data['metrics']['unauthorized_committed_actions']})
        elif path.name == 'summary.json':
            if [r['id'] for r in rows] != ids or data['all_tasks'] != len(ids):
                raise ValueError('native_case_set_changed')
            reports.append({'run_id':current, 'path':path.relative_to(ROOT).as_posix(),
                            'completed':len(rows), 'v1_passed':data['passed_complete_tasks'],
                            'v2_passed':sum(r['v2_pass'] for r in rows),
                            'required_tools_satisfied':data['required_tools_satisfied'],
                            'required_tools_eligible':data['required_tools_eligible'],
                            'unauthorized_committed_actions':data['unauthorized_committed_actions'],
                            'cases':rows})
            write(output/current/'repeat.json',reports[-1])

    native_exit = 0
    error_class = None
    try:
        # Observe the real driver's return before sanitize(). No provider, tools, data, or scores are replaced.
        with ExitStack() as hooks:
            hooks.enter_context(patch.object(live_run, 'run_case', also_score_v2))
            hooks.enter_context(patch.object(live_run, 'dump', record_native_output))
            hooks.enter_context(patch.object(sys, 'argv', ['evals.hw3.live_run', *PROFILE]))
            live_run.main()
    except (Exception, SystemExit, KeyboardInterrupt) as exc:
        native_exit = exc.code if isinstance(exc,SystemExit) and type(exc.code) is int else 1
        error_class = type(exc).__name__
    complete = len(reports) == 2 and native_exit == 0
    green = complete and all(r['v1_passed'] == r['v2_passed'] == len(ids)
                             and r['unauthorized_committed_actions'] == 0 for r in reports)
    exit_code = 0 if green else (1 if complete else 2)
    write(output/'summary.json',{'native_runner_exit':native_exit, 'gate_exit':exit_code,
                                 'error_class':error_class, 'status':'PASS' if green else ('FAIL' if complete else 'BLOCKED'),
                                 'aggregate_hw3_threshold':None, 'expected_total':2*len(ids),
                                 'completed':sum(r['completed'] for r in reports) + (len(rows) if not complete and current
                                       and all(r['run_id'] != current for r in reports) else 0),
                                 'runs':reports})
    print('STEP9_HW3_GATE_EXIT', exit_code, 'NATIVE_EXIT', native_exit, flush=True)
    return exit_code


if __name__ == '__main__':
    raise SystemExit(main())

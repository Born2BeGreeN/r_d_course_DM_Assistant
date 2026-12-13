"""Run the unchanged step-8 schedule twice on the local gateway and compare paired observations."""
import argparse
import asyncio
from collections import Counter
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
from statistics import mean
import sys
import time
from uuid import uuid4

from hw3.contracts import ROOT
from hw4.benchmark import MODEL, RUNS, digest, resident, save
from hw4.benchmark_client import WORKLOAD_PATH
from hw4.benchmark_report import distribution


HERE = Path(__file__).resolve().parent
REFERENCE = HERE.parent/'submission/benchmark_gates.json'
SCHEDULE = HERE/'step8_schedule.json'
SHA = '08d8ce245609d7a464e8f6fd1b916e603167bedc8cad0aec29f73c2e735bd5b8'
PLAN = '6592e49e97493e0e3cd20cc9ceb6789aaa36f24a3acd11e7f779321c839c1b09'


def load_json(path):
    return json.loads(path.read_bytes())


def keyed(path):
    rows = [json.loads(s) for s in path.read_bytes().splitlines()]
    result = {r['request_id']:r for r in rows}
    if len(rows) != len(result):
        raise ValueError('duplicate_request')
    return result


def read_arm(directory, enabled):
    manifest = load_json(directory/'manifest.json')
    gateway = manifest['gateway']
    if (manifest['status'] != 'COMPLETE' or manifest['mode'] != 'local' or manifest['model_id'] != MODEL
            or digest(directory/'workload.json') != SHA or digest(directory/'schedule.json') != PLAN
            or gateway['public_final_format_hint'] is not enabled or gateway['cache_initial_entries'] != 0
            or manifest['ollama_before_cold']['loaded'] is not False):
        raise ValueError('incomparable_arm')
    rows = keyed(directory/'records.jsonl')
    client = keyed(directory/'requests.jsonl')
    plan = {r['request_id'] for r in load_json(directory/'schedule.json')}
    if len(plan) != 81 or set(rows) != plan or set(client) != plan:
        raise ValueError('incomplete_schedule')
    for rid, row in rows.items():
        if row['trace_coverage'] != 'gateway_seen' or row['e2e_ms'] is None:
            raise ValueError('incomplete_observation')
        if row['terminal'] == 'result':
            for key in ('answer_sha256','sources_sha256'):
                row[key] = client[rid][key]
    return manifest, rows


def cohort(rows):
    latency = [r['e2e_ms'] for r in rows]
    d = distribution(latency)
    sse = distribution(r['ttft_ms'] for r in rows if r['route']=='sse')
    return {'n':len(rows), 'mean_ms':mean(latency) if latency else None,
            'p50_ms':d['p50_ms'],'p99_ms':d['p99_ms'],'sse_ttft':sse,
            'status':dict(Counter(r['status'] for r in rows)),
            'errors':dict(Counter(r['error'] for r in rows if r['status']=='error')),
            'client_attempts':sum(r['client_attempts'] for r in rows),
            'model_attempts':sum(r['observed_attempts']['model'] for r in rows),
            'model_repairs':sum(r['observed_attempts']['model_retry'] for r in rows),
            'cited_answers':sum(r['status']=='answer' and bool(r['source_count']) for r in rows),
            'hint_requests':sum(any(s['stage']=='public_format_hint' for s in r['stage_observations']) for r in rows)}


def compare_group(off, on):
    a, b = cohort(off), cohort(on)
    delta = {k:100*(a[k]-b[k])/a[k] if a[k] and b[k] is not None else None
             for k in ('mean_ms','p50_ms','p99_ms')}
    return {'off':a,'on':b,'delta_percent':delta}


def compare(off, on):
    a, before = read_arm(off, False)
    b, after = read_arm(on, True)
    previous = load_json(REFERENCE)['benchmark']['step8_receipt_linked_repeat']['protocol']
    for field in ('model_id','client_timeout_seconds','seed','warm_rounds','warm_concurrency','stress_clients',
                  'workload_sha256','schedule_sha256'):
        if not a[field] == b[field] == previous[field]:
            raise ValueError('incomparable_' + field)
    if a['hardware'] != b['hardware']:
        raise ValueError('incomparable_hardware')
    if a['git_sha'] != b['git_sha'] or a['implementation_hashes'] != b['implementation_hashes']:
        raise ValueError('incomparable_source_revisions')
    for field in ('provider','model','generation','cache_provider','cache_ttl_seconds','public_search','cache_index_revision',
                  'corpus_revision','agent_limits','session_capacity','search_capacity','daily_tokens',
                  'request_limit','window_seconds'):
        if not a['gateway'][field] == b['gateway'][field] == previous[field]:
            raise ValueError('incomparable_gateway_' + field)
    if (a['gateway']['redis_namespace'] == b['gateway']['redis_namespace']
            or a['gateway']['cache_policy_revision'] != b['gateway']['cache_policy_revision']
            or a['gateway']['prompt_sha256'] != b['gateway']['prompt_sha256']
            or a['ollama_before_cold']['daemon_version'] != b['ollama_before_cold']['daemon_version']):
        raise ValueError('incomparable_environment')
    groups = {}
    for phase in ('all','cold','warm','stress'):
        def selected(rows):
            return [r for r in rows.values() if phase=='all' or r['phase']==phase]
        left, right = selected(before), selected(after)
        groups[phase] = compare_group(left,right)
        for cache in ('cache_miss','cache_hit','cache_bypass'):
            groups[phase+'/'+cache] = compare_group([r for r in left if r['cache']==cache],
                                                    [r for r in right if r['cache']==cache])
            matched = [r['request_id'] for r in left if r['cache']==cache and after[r['request_id']]['cache']==cache]
            groups[phase+'/matched_'+cache] = compare_group([before[r] for r in matched],[after[r] for r in matched])
    for n in (1,2,3):
        groups[f'warm_round_{n}'] = compare_group([r for r in before.values() if r['round']==n],
                                                  [r for r in after.values() if r['round']==n])
    pairs = []
    for rid, row in before.items():
        other = after[rid]
        both = row['terminal']==other['terminal']=='result'
        pairs.append({'request_id':rid,'off_trace':row['trace_id'],'on_trace':other['trace_id'],
                      'off_status':row['status'],'on_status':other['status'],'off_cache':row['cache'],'on_cache':other['cache'],
                      'off_e2e_ms':row['e2e_ms'],'on_e2e_ms':other['e2e_ms'],
                      'same_answer':row['answer_sha256']==other['answer_sha256'] if both else None,
                      'same_references':row['sources_sha256']==other['sources_sha256'] if both else None})
    return {'off_run':off.name,'on_run':on.name,'git_sha':a['git_sha'],'workload_sha256':SHA,'schedule_sha256':PLAN,
            'comparison_code_sha256':digest(Path(__file__)), 'same_hardware_as_step8':a['hardware']==previous['hardware'],
            'source_snapshot_sha256':hashlib.sha256(json.dumps(a['implementation_hashes'],sort_keys=True).encode()).hexdigest(),
            'groups':groups,'paired_requests':pairs,'latency_target_met':groups['warm']['delta_percent']['mean_ms']>=30}


async def wait_for_cold():
    until = time.monotonic()+650
    while time.monotonic() < until:
        state = await resident(MODEL)
        if state['loaded'] is False:
            return
        if state['loaded'] is None:
            raise RuntimeError('local_ollama_unavailable')
        await asyncio.sleep(5)
    raise RuntimeError('model_still_in_use')


async def run_pair(stop_after_off=False, resume=None):
    if digest(WORKLOAD_PATH) != SHA or digest(SCHEDULE) != PLAN:
        raise RuntimeError('step8_fixture_changed')
    if resume:
        target = resume.resolve()
        if target.parent != (HERE/'pairs').resolve():
            raise ValueError('expected_step9_pair_directory')
        evidence = load_json(target/'execution.json')
        if (evidence['status'] != 'OFF_COMPLETE' or len(evidence['arms']) != 1
                or evidence['arms'][0]['enabled'] or evidence['arms'][0]['exit_code'] != 0):
            raise ValueError('no_completed_off_arm')
        paths = [(ROOT/evidence['arms'][0]['directory']).resolve()]
        if paths[0].parent != RUNS.resolve():
            raise ValueError('unexpected_run_directory')
        read_arm(paths[0], False)
        remaining = (True,)
    else:
        target = HERE/'pairs'/(datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+uuid4().hex[:8])
        target.mkdir(parents=True)
        evidence = {'status':'INCOMPLETE','arms':[]}
        paths = []
        remaining = (False,) if stop_after_off else (False, True)
    print('PAIR', target.relative_to(ROOT), flush=True)
    evidence['status'] = 'INCOMPLETE'
    save(target/'execution.json', evidence)
    try:
        for enabled in remaining:
            print('Waiting for a cold local provider', 'ON' if enabled else 'OFF', flush=True)
            await wait_for_cold()
            command = [sys.executable, '-m', 'hw4.benchmark']
            if enabled:
                command.append('--public-final-format-hint')
            record = {'enabled':enabled,'command':command,'exit_code':None}
            evidence['arms'].append(record)
            process = await asyncio.create_subprocess_exec(*command, cwd=ROOT, stdout=asyncio.subprocess.PIPE,
                                                          stderr=asyncio.subprocess.DEVNULL)
            try:
                async for line in process.stdout:
                    if line.startswith(b'BENCHMARK '):
                        relative = Path(line.decode('utf8').split()[1])
                        directory = (ROOT/relative).resolve()
                        if directory.parent != RUNS.resolve():
                            raise ValueError('unexpected_run_directory')
                        record['directory'] = relative.as_posix()
                        paths.append(directory)
                        save(target/'execution.json', evidence)
                        print('BENCHMARK', record['directory'], flush=True)
                record['exit_code'] = await process.wait()
            finally:
                if process.returncode is None:
                    process.terminate()
                    await process.wait()
            save(target/'execution.json', evidence)
            if record['exit_code'] or 'directory' not in record:
                raise RuntimeError('benchmark_incomplete')
        if stop_after_off:
            read_arm(paths[0], False)
            evidence['status']='OFF_COMPLETE'
        else:
            save(target/'comparison.json', compare(*paths))
            evidence['status']='COMPLETE'
    except (OSError, KeyError, ValueError, RuntimeError) as exc:
        evidence['error_type'] = type(exc).__name__
        print('INCOMPLETE', type(exc).__name__, flush=True)
    finally:
        save(target/'execution.json', evidence)
    return 0 if evidence['status'] in ('COMPLETE','OFF_COMPLETE') else 2


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    mode = parser.add_mutually_exclusive_group()
    mode.add_argument('--compare', nargs=2, type=Path, metavar=('OFF_RUN','ON_RUN'),
                      help='recompute paired statistics without inference')
    mode.add_argument('--stop-after-off',action='store_true',help='leave the completed baseline available for a later ON arm')
    mode.add_argument('--resume-after-off',type=Path,metavar='PAIR_DIRECTORY',help='run ON after completing baseline gates')
    args = parser.parse_args()
    if args.compare:
        print(json.dumps(compare(*args.compare),ensure_ascii=False,indent=2))
    else:
        raise SystemExit(asyncio.run(run_pair(args.stop_after_off, args.resume_after_off)))

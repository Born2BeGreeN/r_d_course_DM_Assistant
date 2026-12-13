"""Run the frozen workload over TCP against a disposable instance of the real HW4 API."""
import argparse
import asyncio
import ctypes
from datetime import datetime, timezone
import hashlib
import json
import os
from pathlib import Path
import platform
import shutil
import subprocess
import sys
import uuid

import httpx

from hw3.contracts import ROOT
from hw4.benchmark_client import WORKLOAD_PATH, load_workload, planned_requests, run_workload


RUNS = ROOT / 'evals/hw4/benchmark_runs'
MODEL = 'qwen3-hw4-instruct:4b'
OLLAMA = 'http://127.0.0.1:11434'


def now():
    return datetime.now(timezone.utc)


def save(path, value):
    tmp = path.with_suffix('.tmp')
    tmp.write_text(json.dumps(value, ensure_ascii=False, allow_nan=False, indent=2)+'\n', encoding='utf-8')
    tmp.replace(path)


def digest(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


def command(args):
    try:
        done = subprocess.run(args, cwd=ROOT, capture_output=True, text=True, timeout=12, check=False)
        return done.stdout.strip() if done.returncode == 0 else None
    except (OSError, subprocess.TimeoutExpired):
        return None


def machine():
    ram = None
    cpu = platform.processor()
    if sys.platform == 'win32':
        import winreg
        with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, r'HARDWARE\DESCRIPTION\System\CentralProcessor\0') as k:
            cpu = winreg.QueryValueEx(k, 'ProcessorNameString')[0].strip()
        kib = ctypes.c_ulonglong()
        if ctypes.windll.kernel32.GetPhysicallyInstalledSystemMemory(ctypes.byref(kib)):
            ram = kib.value * 1024
    elif hasattr(os, 'sysconf'):
        try:
            ram = os.sysconf('SC_PHYS_PAGES') * os.sysconf('SC_PAGE_SIZE')
        except (OSError, ValueError):
            pass
    gpus = command(['nvidia-smi','--query-gpu=name,memory.total,driver_version','--format=csv,noheader,nounits'])
    return {'os': platform.platform(), 'arch': platform.machine(), 'python': platform.python_version(),
            'cpu': cpu, 'logical_processors': os.cpu_count(), 'ram_bytes': ram,
            'nvidia_name_vram_mib_driver': gpus.splitlines() if gpus else None}


def provenance():
    paths = set()
    for module in ('hw4', 'hw3', 'hw2'):
        paths.update((ROOT/module).glob('*.py'))
        paths.add(ROOT/module/'uv.lock')
    paths.update(p for package in ('hw3','hw4') for p in (ROOT/'prompts'/package).rglob('*') if p.is_file())
    paths.update([ROOT/'data/hw2/chunks.jsonl', ROOT/'data/hw2/manifest.jsonl', ROOT/'data/hw2/tokenizer/lock.json'])
    paths.update((ROOT/'data/hw2/indexes').glob('*/ready.json'))
    return {p.relative_to(ROOT).as_posix(): digest(p) for p in sorted(paths) if p.is_file()}


async def resident(model):
    """Non-generating inspection. Do not unload a shared daemon or claim an OS-cold run."""
    try:
        async with httpx.AsyncClient(base_url=OLLAMA, trust_env=False, timeout=3) as client:
            ps = (await client.get('/api/ps')).raise_for_status().json()['models']
            version = (await client.get('/api/version')).raise_for_status().json()['version']
            row = next((r for r in ps if r.get('name') == model), None)
            return {'loaded': row is not None, 'size_vram': row.get('size_vram') if row else None,
                    'daemon_version': version}
    except (httpx.HTTPError, ValueError, TypeError, KeyError):
        return {'loaded': None, 'size_vram': None, 'daemon_version': None}


async def client_process(directory):
    workload = load_workload(directory/'workload.json')
    manifest = json.loads((directory/'manifest.json').read_text(encoding='utf8'))
    if digest(directory/'workload.json') != manifest['workload_sha256']:
        raise ValueError('workload_changed')
    schedule = directory/'schedule.json'
    if digest(schedule) != manifest['schedule_sha256'] or json.loads(schedule.read_bytes()) != planned_requests(workload):
        raise ValueError('schedule_changed')
    with (directory/'requests.jsonl').open('x', encoding='utf8', buffering=1) as journal:
        def completed(record):
            journal.write(json.dumps(record, allow_nan=False, separators=(',', ':'))+'\n')
            journal.flush()
        await run_workload(os.environ['HW4_BENCH_URL'], os.environ['HW4_BENCH_KEY'], workload=workload,
                           on_record=completed, timeout_seconds=manifest['client_timeout_seconds'])


async def execute(args):
    from hw4.benchmark_service import BenchmarkUnavailable, local_gateway
    directory = RUNS/(now().strftime('%Y%m%dT%H%M%SZ')+'_'+uuid.uuid4().hex[:8])
    directory.mkdir(parents=True)
    workload = load_workload()
    shutil.copyfile(WORKLOAD_PATH, directory/'workload.json')
    schedule = planned_requests(workload)
    save(directory/'schedule.json', schedule)
    started = now()
    metadata = {'status':'INCOMPLETE', 'started_utc':started.isoformat(), 'measurement_date_utc':started.date().isoformat(),
                'mode':'paid' if args.paid else 'local', 'model_id':MODEL,
                'git_sha':command(['git','rev-parse','HEAD']),
                'dirty_worktree':bool(command(['git','status','--porcelain'])),
                'implementation_hashes':provenance(), 'hardware':machine(),
                'workload_sha256':digest(directory/'workload.json'), 'schedule_sha256':digest(directory/'schedule.json'),
                'expected_requests':len(schedule), 'seed':workload['seed'], 'warm_rounds':workload['warm_rounds'],
                'warm_concurrency':workload['warm_concurrency'], 'stress_clients':workload['stress_clients'],
                'client_timeout_seconds':args.timeout, 'client_retries':0,
                'quantile':'nearest rank: sorted finite observations[ceil(p*n)-1]; N/A for n=0',
                'command':subprocess.list2cmdline([r'.\hw4\.venv\Scripts\python.exe','-m','hw4.benchmark',*sys.argv[1:]]),
                'state_scope':'new Redis prefix and ephemeral session state, only public_lookup',
                'judge_calls':0,'tariffs':[],
                'local_charge_basis':{'mode':'local hardware', 'source_url':'https://ollama.com/pricing',
                                      'public_source_checked_date':'2026-12-13','infrastructure_usd':None}}
    save(directory/'manifest.json', metadata)
    print('BENCHMARK',directory.relative_to(ROOT).as_posix(),flush=True)
    paid = None
    code = 2
    try:
        if args.paid:
            from hw4.benchmark_paid import PaidComparison, verify_published_tariff
            paid = PaidComparison.from_cli(directory, args.cap_usd, args.tariff_date)
            async with httpx.AsyncClient(timeout=10,trust_env=False,follow_redirects=False) as public_docs:
                metadata['verified_tariff_source'] = await verify_published_tariff(public_docs)
            metadata.update(model_id=paid.identity['tag'], tariffs=[paid.tariff],
                            paid_budget_before=paid.budget.summary())
        async with local_gateway(directory, model=MODEL, context=4096, ollama_url=OLLAMA,
                                 redis_url=args.redis_url, paid=paid,
                                 public_final_format_hint=args.public_final_format_hint) as gateway:
            metadata['gateway'] = gateway.manifest
            if not args.paid:
                metadata['ollama_before_cold'] = await resident(MODEL)
            save(directory/'manifest.json', metadata)
            # The load generator has its own process and event loop, without inherited server credentials.
            env = {k:v for k,v in os.environ.items() if k.upper() in {
                'PATH','SYSTEMROOT','WINDIR','HOME','USERPROFILE','TEMP','TMP','TMPDIR','PATHEXT','LANG','LC_ALL'}}
            env.update(HW4_BENCH_URL=gateway.base_url, HW4_BENCH_KEY=gateway.api_key, PYTHONUTF8='1')
            child = await asyncio.create_subprocess_exec(sys.executable,'-m','hw4.benchmark','--client-run',str(directory),
                                                         cwd=ROOT,env=env)
            try:
                rc = await child.wait()
            finally:
                if child.returncode is None:
                    child.terminate()
                    await child.wait()
            if rc:
                raise RuntimeError('benchmark_client_failed')
            if not args.paid:
                metadata['ollama_after_stress'] = await resident(MODEL)
        requests = [json.loads(line) for line in (directory/'requests.jsonl').read_text(encoding='utf8').splitlines()]
        expected = {r['request_id'] for r in schedule}
        complete = len(requests)==len(schedule) and {r['request_id'] for r in requests}==expected
        if not complete:
            raise RuntimeError('schedule_incomplete')
        code = 0
    except BenchmarkUnavailable as exc:
        metadata['blocker'] = str(exc) if str(exc).replace('_','').isalnum() else 'benchmark_dependency_unavailable'
    except (KeyboardInterrupt, asyncio.CancelledError):
        metadata['blocker'] = 'interrupted'
    except Exception as exc:
        # Record only finite diagnostic codes, never exception details from libraries.
        known = {'benchmark_client_failed', 'schedule_incomplete', 'invalid_paid_cap', 'paid_tariff_unverified',
                 'verify_current_standard_tariff_first','missing_dedicated_paid_benchmark_credential'}
        metadata['blocker'] = exc.args[0] if len(exc.args)==1 and type(exc.args[0]) is str and exc.args[0] in known else type(exc).__name__
    finally:
        metadata['finished_utc'] = now().isoformat()
        metadata['status'] = 'COMPLETE' if code == 0 else 'INCOMPLETE'
        if paid is not None:
            metadata['paid_budget_after'] = paid.budget.summary()
        save(directory/'manifest.json', metadata)
        from hw4.benchmark_report import write_report
        write_report(directory)
    print(metadata['status'], metadata.get('blocker',''),directory.relative_to(ROOT).as_posix(),flush=True)
    return code


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--redis-url', default='redis://127.0.0.1:6379/0', choices=['redis://127.0.0.1:6379/0'])
    parser.add_argument('--timeout', type=int, default=240, choices=range(181,601), metavar='181..600')
    parser.add_argument('--paid',action='store_true',help='explicitly authorize the separate capped OpenAI comparison')
    parser.add_argument('--public-final-format-hint', action='store_true',
                        help='use the experimental post-search final JSON hint on the disposable public gateway')
    parser.add_argument('--cap-usd',help='immutable total spend cap shared across paid benchmark runs (up to 1 USD)')
    parser.add_argument('--tariff-date',help='UTC date when operator checked the documented standard tariff')
    parser.add_argument('--client-run',type=Path,help=argparse.SUPPRESS)
    args = parser.parse_args()
    if args.client_run:
        asyncio.run(client_process(args.client_run))
        return 0
    if bool(args.cap_usd or args.tariff_date) != args.paid or args.paid and not (args.cap_usd and args.tariff_date):
        parser.error('paid mode requires --paid, --cap-usd and --tariff-date together')
    if args.paid:
        from hw4.benchmark_paid import authorized_cap
        try:
            authorized_cap(args.cap_usd)
            if args.tariff_date != now().date().isoformat():
                raise ValueError
        except ValueError:
            parser.error('use a positive cap up to USD 1 and the current UTC tariff verification date')
    return asyncio.run(execute(args))


if __name__ == '__main__':
    raise SystemExit(main())

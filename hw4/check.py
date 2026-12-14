"""Record one real command with its exit code; never overwrite evidence."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import time

from hw3 import DEFAULT_LOCAL_MODEL


ROOT = Path(__file__).resolve().parents[1]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('name')
    parser.add_argument('--kind', choices=['unit', 'integrity', 'setup', 'behavioral'], required=True)
    parser.add_argument('command', nargs=argparse.REMAINDER)
    args = parser.parse_args()
    command = args.command
    if command[:1] == ['--']:
        command = command[1:]
    directory = ROOT / 'evals/hw4/evidence' / (datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ') + '_' + args.name)
    directory.mkdir(parents=True)
    env = dict(os.environ, PYTHONUTF8='1', HW3_PROVIDER='ollama', HW3_MODEL=os.environ.get('HW3_MODEL') or DEFAULT_LOCAL_MODEL)
    start = time.monotonic()
    metadata = {'command': command, 'cwd': str(ROOT), 'kind': args.kind, 'origin': 'newly_measured', 'status': 'RUNNING'}
    (directory / 'result.json').write_text(json.dumps(metadata, indent=2), encoding='utf-8')
    with (directory / 'console.log').open('x', encoding='utf-8') as stream:
        run = subprocess.run(command, cwd=ROOT, env=env, stdout=stream, stderr=subprocess.STDOUT)
    metadata.update(exit_code=run.returncode, duration_s=round(time.monotonic()-start, 3),
                    status=('PASS' if run.returncode == 0 else
                            'BLOCKED' if run.returncode == 2 and args.kind in ('integrity', 'behavioral') else 'FAIL'))
    (directory / 'result.json').write_text(json.dumps(metadata, indent=2), encoding='utf-8')
    print(str(directory), json.dumps(metadata))
    return run.returncode


if __name__ == '__main__':
    raise SystemExit(main())

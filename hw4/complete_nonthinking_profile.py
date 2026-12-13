"""Finish the explicitly requested local profile check after an asset download."""
import argparse
import asyncio
from datetime import datetime, timezone
import json
from pathlib import Path
import re
import subprocess
import time
from types import SimpleNamespace

import httpx

from hw4.baseline import ROOT, sha
from hw4.probe_nonthinking import probe

BASE = 'qwen3:4b-instruct-2507-q4_K_M'
MODEL = 'qwen3-hw4-instruct:4b'
PROFILE = Path('prompts/hw4/ollama/qwen3_instruct_nothink_v1.Modelfile')


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live', action='store_true', required=True)
    parser.add_argument('--wait-for-setup', type=Path)
    parser.add_argument('--output', type=Path, required=True)
    args = parser.parse_args()
    output = args.output.resolve()
    output.mkdir(parents=True, exist_ok=False)

    def status(state, reason):
        # This is the current job state, not an archived measurement.
        value = {'status': state, 'reason': reason,
                 'updated_utc': datetime.now(timezone.utc).isoformat()}
        temporary = output/'job_status.tmp'
        temporary.write_text(json.dumps(value, indent=2), encoding='utf-8')
        temporary.replace(output/'job_status.json')
        print(json.dumps(value), flush=True)

    status('BLOCKED', 'model_assets_not_verified_yet')
    if args.wait_for_setup:
        deadline = time.monotonic()+7200
        while True:
            try:
                setup = json.loads(args.wait_for_setup.read_text(encoding='utf-8'))
            except (FileNotFoundError, json.JSONDecodeError):
                setup = {'status': 'RUNNING'}
            if setup['status'] != 'RUNNING':
                if setup['status'] != 'PASS':
                    status('BLOCKED', 'asset_download_failed; see setup evidence')
                    return 2
                break
            if time.monotonic() >= deadline:
                status('BLOCKED', 'asset_wait_limit_7200_seconds')
                return 2
            time.sleep(10)

    try:
        with httpx.Client(base_url='http://127.0.0.1:11434', trust_env=False, timeout=30) as client:
            def tags():
                response = client.get('/api/tags')
                response.raise_for_status()
                return {m['name']: m['digest'] for m in response.json()['models']}

            def show(model):
                response = client.post('/api/show', json={'model': model})
                response.raise_for_status()
                return response.json()

            before = tags()
            if BASE not in before:
                status('BLOCKED', 'missing_local_model: '+BASE)
                return 2
            base = show(BASE)
            info = base['model_info']
            if (info.get('general.finetune') != 'Instruct'
                    or str(info.get('general.version')) != '2507'
                    or not {'completion', 'tools'} <= set(base.get('capabilities', []))):
                status('BLOCKED', 'unexpected_model_identity_or_capabilities')
                return 2
            status('RUNNING', 'building_and_verifying_separate_instruct_profile')
            build = {'reused': MODEL in before}
            if MODEL not in before:
                command = ['ollama', 'create', MODEL, '-f', str(PROFILE)]
                started = time.monotonic()
                run = subprocess.run(command, cwd=ROOT, capture_output=True,
                                     text=True, encoding='utf-8', timeout=60)
                build.update(command=command, exit_code=run.returncode,
                             duration_s=round(time.monotonic()-started, 3),
                             stdout=run.stdout, stderr=run.stderr)
                if run.returncode:
                    raise RuntimeError('profile_creation_failed')
            after = tags()
            profile = show(MODEL)
            weight = lambda data: re.search(r'^FROM (.+)$', data['modelfile'], re.M).group(1)
            parameters = lambda data: sorted(' '.join(line.split())
                                             for line in data.get('parameters', '').splitlines())
            checks = {
                'prior_tags_unchanged': all(after.get(k) == v for k, v in before.items()),
                'same_instruct_weights': weight(base) == weight(profile),
                'same_instruct_parameters': parameters(base) == parameters(profile),
                'same_instruct_template': base['template'] == profile['template'],
            }
            metadata = {'base': BASE, 'model': MODEL, 'before_tags': before,
                        'after_tags': after, 'checks': checks, 'build': build,
                        'profile_sha256': sha(ROOT/PROFILE),
                        'base_general': {k: v for k, v in info.items() if k.startswith('general.')},
                        'base_template_source': base.get('template_source'),
                        'profile_template_source': profile.get('template_source'),
                        'base_weight': weight(base), 'profile_weight': weight(profile),
                        'source_sha256': {p: sha(ROOT/p) for p in
                            ('hw4/complete_nonthinking_profile.py', 'hw4/probe_nonthinking.py')}}
            with (output/'profile_verification.json').open('x', encoding='utf-8') as stream:
                json.dump(metadata, stream, indent=2)
            if not all(checks.values()):
                raise RuntimeError('profile_identity_mismatch')
        status('RUNNING', 'two_real_local_runtime_repeats; unchanged validation and budgets')
        code = asyncio.run(probe(SimpleNamespace(model=MODEL, profile=PROFILE,
                                                repeats=2, output=output/'live')))
        status('PASS' if code == 0 else 'FAIL', 'see live/report.json and unmodified content files')
        return code
    except Exception as error:
        status('FAIL', type(error).__name__)
        raise


if __name__ == '__main__':
    raise SystemExit(main())

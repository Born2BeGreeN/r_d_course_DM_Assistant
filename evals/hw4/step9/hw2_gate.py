"""Run the current calibrated HW2 protocol in an isolated loopback environment.

From the HW4 worktree root, use the same fresh NAME in all five commands:
python -m evals.hw4.step9.hw2_gate stage NAME --model-cache PATH_TO_OLLAMA_MODELS
python -m evals.hw4.step9.hw2_gate prepare NAME
python -m evals.hw4.step9.hw2_gate off NAME
python -m evals.hw4.step9.hw2_gate on NAME
python -m evals.hw4.step9.hw2_gate stop NAME
"""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import re
import shutil
import subprocess
import sys
from evals.hw2.ollama_profile import PROFILE, manifest_path

ROOT = Path(__file__).resolve().parents[3]
EVIDENCE = ROOT / 'evals/hw4/step9'
IMAGE = PROFILE['ollama_image']
PYTHON = 'python:3.12.12-slim'
MODEL_DIGEST = PROFILE['model_digest']
GATE = ['uv', 'run', '--project', 'hw2', '--locked', 'python', '-m', 'evals.hw2.e2e']


def checksum(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def save(path, value):
    with path.open('x', encoding='utf8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write('\n')


def copy_new(src, dst):
    dst.parent.mkdir(parents=True, exist_ok=True)
    with src.open('rb') as reader, dst.open('xb') as writer:
        shutil.copyfileobj(reader, writer, 1024*1024)


def stage(repo, models):
    paths = ['hw2','evals/hw2','evals/__init__.py','prompts/hw2',PROFILE['modelfile'],'src','results/hw2',
             'data/hw2','.github/workflows/hw2-evals.yml','scripts/hw2-ci.sh','scripts/hw2-collect.py']
    tracked = subprocess.check_output(['git','ls-files','-z','--',*paths], cwd=ROOT).split(b'\0')
    inputs = {Path(p.decode('utf8')) for p in tracked if p}
    # Include the actual versioned protocol inputs even for a local, uncommitted migration.
    protocol = Path('evals/hw2/policies/run_protocol_v5.json')
    binding = json.loads((ROOT/protocol).read_bytes())
    inputs.update(Path(p) for p in binding['files'])
    if not binding.get('calibration_report'):
        raise ValueError('HW2 v5 requires a verified calibration report before staging the evaluated snapshot')
    inputs.update((protocol, Path('evals/hw2/answers')/binding['answer_freeze'], Path(binding['calibration_report']),
                   Path('evals/hw2/ollama_profile.py')))
    for name in ('downloads','models','tokenizer'):
        inputs.update(p.relative_to(ROOT) for p in (ROOT/'data/hw2'/name).rglob('*') if p.is_file())
    for rel in sorted(inputs):
        copy_new(ROOT/rel, repo/rel)
    cache = repo/'.cache/hw2-ollama'
    blobs = set()
    for model, expected in ((PROFILE['base_model'], PROFILE['base_digest']), (PROFILE['model'], MODEL_DIGEST)):
        source = manifest_path(models, model)
        if checksum(source) != expected:
            # A legacy wrapper records the upstream manifest as a separate content-addressed blob.
            source = models/'blobs'/('sha256-'+expected)
        if checksum(source) != expected:
            raise ValueError('missing calibrated manifest: '+model)
        name, tag = model.split(':')
        copy_new(source, cache/'manifests-v2/ollama.com/library'/name/tag)
        row = json.loads(source.read_bytes())
        for layer in [row['config'], *row['layers']]:
            if not re.fullmatch('sha256:[a-f0-9]{64}', layer['digest']):
                raise ValueError('invalid model blob digest')
            blobs.add(Path('blobs')/layer['digest'].replace(':','-'))
    for rel in sorted(blobs):
        copy_new(models/rel, cache/rel)
    # The official prepare/profile validate the freeze, corpus, canonical manifest and actual blobs.


def run_command(directory, label, command, *, check=True):
    started = datetime.now(timezone.utc)
    print(label, flush=True)
    with (directory/(label+'.log')).open('xb') as log:
        code = subprocess.run(command, stdout=log, stderr=subprocess.STDOUT).returncode
    save(directory/(label+'.json'), {'command':command, 'started_utc':started.isoformat(),
                                    'finished_utc':datetime.now(timezone.utc).isoformat(),'exit_code':code})
    if check and code:
        raise SystemExit(code)
    return code


def provider_profile(directory, repo, runner, service, release=None):
    cache = repo/'.cache/hw2-ollama'
    for model, expected in ((PROFILE['base_model'], PROFILE['base_digest']), (PROFILE['model'], MODEL_DIGEST)):
        if checksum(manifest_path(cache, model)) != expected:
            raise ValueError('unexpected staged model manifest: '+model)
    extra = []
    image = [IMAGE]
    if release:
        proof = json.loads((release/'verified.json').read_bytes())
        from evals.hw4.step9.hw2_release import SHA
        if proof['sha256'] != SHA or checksum(release/'cpu/bin/ollama') != proof['executable_sha256']:
            raise ValueError('release proof or executable mismatch')
        copy_new(release/'verified.json',directory/'release-provenance.json')
        extra = ['--mount', f'type=bind,src={release/"cpu"},dst=/opt/ollama,readonly',
                 '--entrypoint','/opt/ollama/bin/ollama']
        image = [PYTHON,'serve']
    run_command(directory,'provider',['docker','run','-d','--rm','--name',service,'--cpus=4','--memory=6g',
        '--network','container:'+runner,'-e','OLLAMA_HOST=127.0.0.1:11434','-e','OLLAMA_MODELS=/models',
        '-e','OLLAMA_NO_CLOUD=1','-e','OLLAMA_NUM_PARALLEL=1','-e','OLLAMA_MAX_LOADED_MODELS=1','--mount',
        # Ollama initializes manifests-v2 when it first lists this disposable model copy.
        f'type=bind,src={repo/".cache/hw2-ollama"},dst=/models',*extra,*image])
    entry = ['docker','exec',runner]
    run_command(directory,'ready',entry+['python','-c',
        'import time, urllib.request\nfor _ in range(30):\n try:\n  urllib.request.urlopen("http://localhost:11434/api/version",timeout=1).close(); break\n except OSError: time.sleep(1)\nelse: raise SystemExit(2)'])
    run_command(directory,'profile',entry+GATE[:-1]+['evals.hw2.ci','profile'])
    for name in ('prepared','profile','ollama-runtime','ollama-cache'):
        copy_new(repo/'results/hw2/ci'/(name+'.json'),directory/(name+'-evidence.json'))


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('phase', choices=('stage','prepare','sync-wheelhouse','prepare-inputs',
                                          'prepare-release','prepare-image','off','on','stop'))
    parser.add_argument('name', help='fresh alphanumeric invocation ID')
    parser.add_argument('--model-cache', type=Path)
    args = parser.parse_args()
    if not re.fullmatch('[a-z0-9]{1,36}', args.name):
        parser.error('invalid invocation ID')
    repo = ROOT/'hw4/runtime'/('hw2-step9-'+args.name)/'repo'
    base = EVIDENCE/('hw2-'+args.name)
    service, runner = ('hw4-step9-hw2-'+args.name+suffix for suffix in ('-ollama','-runner'))
    if args.phase == 'stage':
        if args.model_cache is None:
            parser.error('pass the installed Ollama models directory')
        base.mkdir(exist_ok=False, parents=True)
        repo.mkdir(exist_ok=False, parents=True)
        stage(repo, args.model_cache)
        save(base/'stage.json', {'git_sha':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
                                'lock_sha256':checksum(repo/'hw2/uv.lock'), 'model_digest_expected':MODEL_DIGEST,
                                'base_digest_expected':PROFILE['base_digest'],
                                'calibrated_image':IMAGE, 'python_image':PYTHON})
        return 0
    if not (base/'stage.json').is_file():
        parser.error('complete staging first')
    staged = json.loads((base/'stage.json').read_bytes())
    if args.phase != 'stop' and (staged.get('model_digest_expected') != MODEL_DIGEST
            or staged.get('base_digest_expected') != PROFILE['base_digest'] or staged.get('calibrated_image') != IMAGE):
        parser.error('this staged run belongs to a different profile; choose a fresh invocation ID for v5')
    directory = base/(args.phase+'-'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%S%fZ'))
    directory.mkdir()
    entry = ['docker','exec',runner]
    if args.phase == 'sync-wheelhouse':
        wheelhouse = '/repo/.wheelhouse'
        run_command(directory,'install-uv',entry+['python','-m','pip','install','--no-index','--find-links',wheelhouse,'uv==0.13.5'])
        run_command(directory,'venv',entry+['python','-m','venv','/opt/hw2-venv'])
        run_command(directory,'wheels',entry+['/opt/hw2-venv/bin/python','-m','pip','install',
            '--no-index','--find-links',wheelhouse,'--require-hashes','-r',wheelhouse+'/requirements.txt'])
        run_command(directory,'sync',entry+['uv','sync','--project','hw2','--locked','--offline','--python','3.12.12'])
        return 0
    if args.phase == 'prepare-inputs':
        return run_command(directory,'prepare',entry+GATE[:-1]+['evals.hw2.ci','prepare'])
    if args.phase in ('prepare-release','prepare-image'):
        completed = list(base.glob('prepare-*/prepare.json'))
        if not any(json.loads(path.read_bytes())['exit_code']==0 for path in completed):
            parser.error('finish the Linux dependency and corpus setup before selecting the provider')
        release = ROOT/('hw4/runtime/hw2-official-linux-'+PROFILE['ollama_version']) if args.phase=='prepare-release' else None
        provider_profile(directory,repo,runner,service,release)
        return 0
    if args.phase == 'prepare':
        run_command(directory,'runner',['docker','run','-d','--rm','--name',runner,
            '--mount',f'type=bind,src={repo},dst=/repo','-w','/repo','-e','PYTHONUTF8=1',
            '-e','UV_PROJECT_ENVIRONMENT=/opt/hw2-venv','-e','UV_PYTHON_DOWNLOADS=never',PYTHON,'sleep','infinity'])
        run_command(directory,'install-uv',entry+['python','-m','pip','install','uv==0.13.5'])
        run_command(directory,'sync',entry+['uv','sync','--project','hw2','--locked','--python','3.12.12'])
        run_command(directory,'prepare',entry+GATE[:-1]+['evals.hw2.ci','prepare'])
        provider_profile(directory,repo,runner,service)
        return 0
    if args.phase == 'stop':
        return run_command(directory,'stop',['docker','stop',service,runner])
    if not list(base.glob('prepare-*/profile-evidence.json')):
        parser.error('full suite requires successful prepare/profile')
    folder = repo/'results/hw2/e2e_v5'
    prior = set(folder.glob('*/report.json'))
    code = run_command(directory,'gate',['docker','exec',runner,*GATE],check=False)
    fresh = set(folder.glob('*/report.json')) - prior
    if len(fresh) != 1:
        raise RuntimeError('expected one new immutable gate report')
    report_path = fresh.pop()
    report = json.loads(report_path.read_bytes())
    if report['exit_code'] != code:
        raise RuntimeError('gate process/report exit mismatch')
    paths = [report_path,report_path.parent/'partial.json']
    paths += [repo/item['answer_log'] for item in report['items'] if 'answer_log' in item]
    for path in paths:
        if path.is_file():
            copy_new(path, ROOT/path.relative_to(repo))
    items = []
    for row in report['items']:
        d = row.get('deterministic',{})
        pairs = {stage:[d.get(stage,{}).get(k) for k in ('found','required')] for stage in ('facts','citations')}
        faith = row.get('faithfulness',{})
        items.append(dict(id=row['question_id'], binary=row.get('binary',{}).get('verdict'),
            expected_answerable=d.get('expected_answerable'),wrong_abstention=d.get('wrong_abstention'),
            structural_valid=d.get('structural',{}).get('valid'),execution_error=d.get('execution_error'),
            retrieval=[row.get('retrieval',{}).get(k) for k in ('found','required')],
            faithfulness=[faith.get('supported'),faith.get('assessed')],**pairs))
    save(directory/'outcomes.json',dict(arm=args.phase, report=report_path.relative_to(repo).as_posix(),
        report_sha256=checksum(report_path),status=report['status'],exit_code=code, metrics=report.get('metrics'),
        grade_failures=report.get('grade_failures'),infrastructure_failures=report.get('infrastructure_failures'),
        fingerprint=report.get('run_fingerprint'),items=items))
    print(report_path.relative_to(repo),report['status'],code,flush=True)
    return code


if __name__ == '__main__':
    sys.exit(main())

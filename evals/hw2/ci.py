"""Clean-run CPU CI driver. No cached answers, model fallback or automatic reapproval."""
import argparse
import hashlib
import json
import os
import subprocess
import sys
import tempfile
from pathlib import Path
from time import perf_counter
from urllib.request import urlopen

from hw2.retrieval import ROOT, DATA, digest, encoded, fingerprint, scope
from hw2.model_profile import MODEL, MODEL_DIGEST, OLLAMA_VERSION
from evals.hw2.ollama_profile import PROFILE, manifest_path
OUT = ROOT / os.environ.get('HW2_CI_OUTPUT', 'results/hw2/ci')


def write(name, value):
    OUT.mkdir(parents=True, exist_ok=True)
    (OUT/name).write_bytes(encoded(value)+b'\n')


def prepare():
    from hw2.sources import coverage
    from hw2.answer_set import lines, validate
    report = coverage(lines(DATA/'sources.jsonl'), fetch=True)
    write('corpus.json', report)
    if report['course_data_gate'] != 'complete':
        raise ValueError('Approved reproducible corpus gate failed')
    lock = json.loads((DATA/'tokenizer/lock.json').read_bytes())
    for name, expected in lock['sha256'].items():
        target = DATA/'tokenizer'/name
        if not target.exists():
            url = f"https://huggingface.co/{lock['model']}/resolve/{lock['revision']}/{name}"
            with urlopen(url, timeout=180) as response:
                raw = response.read()
            if hashlib.sha256(raw).hexdigest() != expected:
                raise ValueError('Tokenizer download hash mismatch')
            target.write_bytes(raw)
        if digest(target) != expected:
            raise ValueError('Cached tokenizer hash mismatch')
    # Validate the entire frozen corpus, not just the evaluated spans.
    docs = lines(DATA/'manifest.jsonl')
    by_key = {(d['document_id'], d['version'], d['raw_sha256']): d for d in docs}
    for d in docs:
        if digest(ROOT/d['locator']) != d['raw_sha256']:
            raise ValueError('Manifest source bytes changed')
        if hashlib.sha256(d['normalized_text'].encode()).hexdigest() != d['normalized_sha256']:
            raise ValueError('Manifest normalized hash changed')
    for c in lines(DATA/'chunks.jsonl'):
        d = by_key[(c['document_id'], c['version'], c['raw_sha256'])]
        if d['normalized_text'][c['start']:c['end']] != c['text']:
            raise ValueError('Frozen chunk round-trip failed')
    v = validate()
    if v['status'] != 'ready':
        raise ValueError(f'Unreviewed answer labels: {v}')
    from evals.hw2.e2e import preflight
    *_, errors = preflight()
    if errors:
        raise ValueError(errors)
    from hw2.retrieval import build
    from hw2.reranker import Reranker
    build(fetch=True)
    Reranker(fetch=True)
    write('prepared.json', dict(profile=PROFILE, index_id=fingerprint()[0], validation=v))


def verify_ollama_cache(cache, model, expected):
    """Accept a canonical manifest or Ollama's equivalent local wrapper.

    The wrapper can reference the original registry manifest as a separate layer;
    its own file hash then differs from the API model digest. Never accept that
    reference without validating its bytes and equality of the effective layers.
    """
    manifest_file = manifest_path(cache, model)
    manifest = json.loads(manifest_file.read_bytes())
    manifest_type = 'application/vnd.docker.distribution.manifest.v2+json'

    def blob_path(blob):
        algorithm, checksum = blob['digest'].split(':')
        if algorithm != 'sha256' or len(checksum) != 64 or any(c not in '0123456789abcdef' for c in checksum):
            raise ValueError('Invalid Ollama blob digest')
        path = cache/'blobs'/f'sha256-{checksum}'
        if digest(path) != checksum or path.stat().st_size != blob['size']:
            raise ValueError('Cached Ollama blob checksum/size differs')
        return path

    wrapper_hash = digest(manifest_file)
    if wrapper_hash != expected:
        refs = [b for b in manifest['layers'] if b['mediaType'] == manifest_type]
        if len(refs) != 1 or refs[0]['digest'] != 'sha256:'+expected:
            raise ValueError('Cached Ollama manifest does not reference calibrated digest')
        canonical = json.loads(blob_path(refs[0]).read_bytes())
        effective = dict(manifest, layers=[b for b in manifest['layers'] if b != refs[0]])
        if effective != canonical:
            raise ValueError('Ollama wrapper effective layers differ from calibrated manifest')
    for blob in [manifest['config'], *manifest['layers']]:
        blob_path(blob)
    return dict(model=model, local_manifest_sha256=wrapper_hash, canonical_model_digest=expected,
                wrapper=wrapper_hash != expected, all_blob_hashes_and_sizes_verified=True)


def verify_profile():
    from src.ollama import OllamaProvider, OllamaConfig
    from hw2.answer import MODEL as ANSWER, MODEL_DIGEST as ANSWER_DIGEST
    from evals.hw2.judge.binary_v4 import MODEL as JUDGE, MODEL_DIGEST as JDIGEST
    from evals.hw2.calibrate_v4 import validate_report
    from evals.hw2.e2e import BINDING
    binding = json.loads(BINDING.read_bytes())
    if not binding.get('calibration_report'):
        raise ValueError('Missing verified calibration report in the active HW2 protocol')
    calibration = json.loads((ROOT/binding['calibration_report']).read_bytes())
    validate_report(calibration)
    if digest(ROOT/PROFILE['modelfile']) != PROFILE['modelfile_sha256']:
        raise ValueError('Modelfile differs from verified Instruct alias')
    cache = Path(os.environ.get('HW2_OLLAMA_CACHE', ROOT/'.cache/hw2-ollama'))
    if os.environ.get('GITHUB_ACTIONS') == 'true' or cache.exists():
        write('ollama-cache.json', {
            'base': verify_ollama_cache(cache, PROFILE['base_model'], PROFILE['base_digest']),
            'alias': verify_ollama_cache(cache, MODEL, MODEL_DIGEST)})
    if ((MODEL, MODEL_DIGEST, OLLAMA_VERSION) != (PROFILE['model'], PROFILE['model_digest'], PROFILE['ollama_version'])
            or (ANSWER, ANSWER_DIGEST) != (MODEL, MODEL_DIGEST) or (JUDGE, JDIGEST) != (MODEL, MODEL_DIGEST)):
        raise ValueError('Answer/judge configuration differs from calibrated profile')
    runtimes = {}
    for role, model, expected in (('base', PROFILE['base_model'], PROFILE['base_digest']),
                                  ('alias', MODEL, MODEL_DIGEST)):
        provider = OllamaProvider(OllamaConfig(model=model))
        try:
            runtime = provider.runtime()
        finally:
            provider.close()
        if (not runtime.get('ready') or runtime['model']['digest'] != expected
                or runtime['version']['version'] != PROFILE['ollama_version']):
            raise ValueError(f'Local Ollama/{role} revision differs from calibrated profile')
        runtimes[role] = runtime
    write('ollama-runtime.json', runtimes)
    for item in calibration['items']:
        old = item['judge']['runtime']
        if old['model']['digest'] != MODEL_DIGEST or old['version']['version'] != PROFILE['ollama_version']:
            raise ValueError('Calibration uses a different runtime/model')
    # preflight also checks frozen judge prompt/code hashes and actual human verdicts.
    write('profile.json', dict(profile=PROFILE, calibration_report=binding['calibration_report'],
                              calibration_sha256=digest(ROOT/binding['calibration_report']),
                              shared_answer_judge_model=True))


def retrieval():
    from datetime import date
    from hw2.answer_set import lines
    from hw2.retrieval import Search
    from hw2.checkpoint import score, summarize
    directory = ROOT/'evals/hw2/retrieval'
    questions = lines(directory/'questions.jsonl')
    reviews = json.loads((directory/'reviews.json').read_bytes())
    review_map = {r['question_id']: r for r in reviews}
    if len(questions) != 12 or len(reviews) != 12 or {q['question_id'] for q in questions} != set(review_map):
        raise ValueError('Expected exactly 12 reviewed retrieval questions')
    chunks = lines(DATA/'chunks.jsonl')
    docs = lines(DATA/'manifest.jsonl')
    for q in questions:
        review = review_map[q['question_id']]
        if review['status'] != 'approved' or not review['reviewer'] or review['label_sha256'] != hashlib.sha256(encoded(q)).hexdigest():
            raise ValueError('Missing/stale retrieval human review: '+q['question_id'])
        date.fromisoformat(review['reviewed_on'])
        allowed = {c['chunk_id'] for c in scope(chunks, q['filters'])}
        for e in q['required_evidence'] + q['close_distractors']:
            matching = [d for d in docs if d['document_id'] == e['document_id'] and d['raw_sha256'] == e['raw_sha256']]
            if len(matching) != 1 or matching[0]['normalized_text'][e['start']:e['end']] != e['quote']:
                raise ValueError('Retrieval source span changed')
            alternatives = {c['chunk_id'] for c in chunks if c['document_id'] == e['document_id'] and c['raw_sha256'] == e['raw_sha256'] and c['start'] <= e['start'] and c['end'] >= e['end']}
            if alternatives != set(e['alternative_chunk_ids']) or not alternatives or not alternatives <= allowed:
                raise ValueError('Retrieval evidence/scope mapping changed')
    records = []
    modes = ['dense_only', 'hybrid', 'hybrid_rerank']
    search = Search()
    try:
        for q in questions:
            for mode in modes:
                start = perf_counter()
                result = search.query(q['question'], q['filters'], mode, 5, 20)
                records.append(dict(question_id=q['question_id'], latency_s=perf_counter()-start,
                                    retrieval=result, metrics=score(q, result['results'])))
                write('retrieval-partial.json', records)
    finally:
        search.close()
    summary = summarize(records, modes)
    write('retrieval.json', dict(index_id=fingerprint()[0], records=records, summary=summary,
                               questions_sha256=digest(directory/'questions.jsonl'),
                               reviews_sha256=digest(directory/'reviews.json')))
    # The same pre-held-out recall floor, no new tuned threshold.
    policy = json.loads((ROOT/'evals/hw2/policies/thresholds_v1.json').read_bytes())
    minimum = policy['minimum']['retrieval_recall_at_5']
    if summary['hybrid_rerank']['macro_recall_at_5'] < minimum:
        raise ValueError('Current development retrieval below frozen recall threshold')


def negative_test():
    """Disposable synthetic scorer failure; never saved as benchmark evidence."""
    from evals.hw2.scorers import score
    from evals.hw2.e2e import grade
    ref = dict(expected_answerability='answerable', essential_facts=[dict(fact_id='fixture',expected='required fact',accepted_aliases=[],evidence=[])])
    result = dict(decision='insufficient_evidence', claims=[], citations=[], packed_context=[], packing={'included_ids': []},
                  answer='Надані документи не встановлюють відповіді на це запитання.', filters={}, reason='model_abstained')
    s = score(result, ref)
    if s['facts']['found'] != 0 or not s['wrong_abstention']:
        raise AssertionError('Disposable bad answer unexpectedly passed scorer')
    policy = json.loads((ROOT/'evals/hw2/policies/thresholds_v1.json').read_bytes())
    # Complete metric fixture with one deliberately bad quality score.
    bad = dict(policy['minimum'], **policy['maximum'])
    bad.update({k:policy['expected'][k] for k in ('questions','answerable','unanswerable')})
    bad.update(generated_records=20, scored_records=20, essential_fact_match=s['facts']['score'])
    verdict = grade(bad, policy)
    if verdict['exit_code'] != 1 or grade({},policy)['exit_code'] != 2:
        raise AssertionError('Quality/incompleteness exit semantics changed')
    with tempfile.TemporaryDirectory(prefix='hw2-negative-') as temp:
        path = Path(temp)/'exit.json'; path.write_text(json.dumps(verdict))
        child = subprocess.run([sys.executable, '-c', 'import json,sys;sys.exit(json.load(open(sys.argv[1]))["exit_code"])', str(path)])
    if child.returncode == 0:
        raise AssertionError('Gate accepted deliberately incomplete metrics')
    print(f'Disposable scorer/gate rejection verified; child exit={child.returncode}')


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument('command', choices=['prepare','profile','run','negative-test'])
    args = p.parse_args()
    if args.command == 'negative-test':
        negative_test(); return 0
    try:
        write('driver-fingerprint.json', dict(profile=PROFILE, files={p:digest(ROOT/p) for p in (
            'evals/hw2/ci.py','scripts/hw2-ci.sh','scripts/hw2-collect.py',
            '.github/workflows/hw2-evals.yml','hw2/uv.lock','hw2/model_profile.py',
            'evals/hw2/ollama_profile.py',PROFILE['modelfile'])}))
        if args.command == 'prepare': prepare(); return 0
        if args.command == 'profile': verify_profile(); return 0
        verify_profile()
        stages = {}
        try:
            retrieval(); stages['retrieval'] = dict(exit_code=0)
        except Exception as exc:
            stages['retrieval'] = dict(exit_code=2, error=str(exc))
        # Execute current code on all runtime questions even if retrieval quality failed.
        with (OUT/'e2e-console.log').open('w',encoding='utf-8') as log:
            try:
                run = subprocess.run([sys.executable,'-m','evals.hw2.e2e'],cwd=ROOT,stdout=log,stderr=subprocess.STDOUT,timeout=5400)
                stages['e2e'] = dict(exit_code=run.returncode)
            except subprocess.TimeoutExpired:
                stages['e2e'] = dict(exit_code=2,error='E2E exceeded 5400 seconds')
        write('gate.json', stages)
        return 0 if all(s['exit_code']==0 for s in stages.values()) else 1
    except Exception as exc:
        write('failure.json', dict(stage=args.command,error=f'{type(exc).__name__}: {exc}'))
        print(str(exc),file=sys.stderr); return 2


if __name__ == '__main__':
    raise SystemExit(main())

"""Calibrate the frozen Qwen3 judge on the original, already human-reviewed answers."""
from datetime import datetime, timezone
from pathlib import Path
from time import perf_counter
from uuid import uuid4

from evals.hw2.calibration import CAL, read, write
from evals.hw2.calibrate_v3 import comparison
from evals.hw2.judge.binary_v4 import evaluate, payload
from evals.hw2.score_calibration import ready
from hw2.model_profile import MODEL, MODEL_DIGEST, OLLAMA_VERSION, check_runtime
from hw2.retrieval import ROOT, digest


JUDGE_FILES = ('evals/hw2/judge/binary_v4.py', 'evals/hw2/judge/binary_v3.py',
               'evals/hw2/judge/binary_v2.py', 'evals/hw2/judge/prompts/binary_v2.txt',
               'evals/hw2/judge/evaluator.py', 'hw2/contracts.py', 'hw2/model_profile.py', 'src/ollama.py')


def inputs():
    source = ROOT / read(CAL / 'registry.json')['active_run']
    manifest, labels = ready(source)
    refs = {row['case_id']: row for row in read(source / 'references.json')}
    if len(manifest) != len(labels) or len(manifest) < 10 or set(refs) != set(labels):
        raise ValueError('Incomplete reviewed calibration collection')
    hashes = {str(p.relative_to(ROOT).as_posix()): digest(p) for p in (
        CAL/'human_reviews.json', source/'references.json', source/'manifest.json',
        *(ROOT/f for f in JUDGE_FILES))}
    return manifest, labels, refs, hashes


def validate_report(report):
    manifest, labels, refs, hashes = inputs()
    if (report.get('judge_version') != 'binary_v4' or report.get('model') != MODEL
            or report.get('model_digest') != MODEL_DIGEST or report.get('ollama_version') != OLLAMA_VERSION
            or report.get('input_sha256') != hashes or report.get('human_reviews_sha256') != digest(CAL/'human_reviews.json')):
        raise ValueError('Calibration provenance differs from the frozen Qwen3 judge or reviewed inputs')
    items = report['items']
    if [x['case_id'] for x in items] != [m['case_id'] for m in manifest]:
        raise ValueError('Calibration did not score all reviewed answers exactly once')
    for row, case in zip(items, manifest):
        case_id = case['case_id']
        judge = row['judge']
        if (row['human'] != labels[case_id]['overall'] or row['answer_log'] != case['answer_log']
                or row['answer_sha256'] != labels[case_id]['answer_log_sha256']
                or judge.get('model') != MODEL or judge.get('model_digest') != MODEL_DIGEST
                or judge.get('settings', {}).get('think') is not False or judge.get('judge_version') != 'binary_v4'):
            raise ValueError(f'Calibration answer or judge mismatch for {case_id}')
        if judge['status'] == 'ok':
            check_runtime(judge['runtime'])
            expected = payload(read(ROOT/case['answer_log']), refs[case_id])
            calls = judge['calls']
            if (not calls or any(c['input'] != expected for c in calls)
                    or judge['verdict'] not in ('pass','fail')):
                raise ValueError(f'Unverified judge inputs for {case_id}')
            response = calls[-1]['response']
            if (response.get('returned_model') != MODEL or response.get('finish_status') != 'stop'
                    or response.get('metadata', {}).get('think') is not False):
                raise ValueError(f'Unverified model call for {case_id}')
            from evals.hw2.judge.binary_v4 import Verdict
            parsed = Verdict.model_validate_json(response['raw_text'])
            if parsed.verdict != judge['verdict'] or parsed.reason != judge['reason']:
                raise ValueError(f'Calibration verdict differs from provider reply for {case_id}')
        elif judge['status'] != 'eval_error' or judge['verdict'] is not None:
            raise ValueError(f'Invalid calibration error for {case_id}')
    if report['comparison'] != comparison(items):
        raise ValueError('Calibration agreement differs from per-case results')


def main():
    manifest, labels, refs, hashes = inputs()
    folder = ROOT / 'results/hw2/calibration_v4' / (datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ_') + uuid4().hex[:8])
    folder.mkdir(parents=True)
    items = []
    start = perf_counter()
    for case in manifest:
        case_id = case['case_id']
        answer = read(ROOT / case['answer_log'])
        ref = refs[case_id]
        if answer['question'] != ref['question'] or answer['filters'] != ref['scope']:
            raise ValueError(f'Question or scope mismatch for {case_id}')
        judge = evaluate(answer, ref)
        items.append(dict(case_id=case_id, answer_log=case['answer_log'],
                          answer_sha256=digest(ROOT/case['answer_log']), judge=judge, human=labels[case_id]['overall']))
        write(folder/'partial.json', items)
        print(f'Qwen3 judge {len(items)}/{len(manifest)}: {judge["status"]}', flush=True)
    report = dict(judge_version='binary_v4', model=MODEL, model_digest=MODEL_DIGEST, ollama_version=OLLAMA_VERSION,
                  human_reviews_sha256=digest(CAL/'human_reviews.json'), input_sha256=hashes,
                  items=items, comparison=comparison(items), wall_seconds=perf_counter()-start,
                  interpretation='Same previously reviewed development answers, inferred anew. The frozen human verdicts were withheld from the judge.')
    validate_report(report)
    write(folder/'report.json', report)
    print(f'{folder / "report.json"}  agreement={report["comparison"]["agreement"]}', flush=True)
    return 2 if report['comparison']['eval_error_ids'] else 0


if __name__ == '__main__':
    raise SystemExit(main())

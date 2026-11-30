"""Score a completed blind human calibration round; refuse premature machine reveal."""
import argparse
from datetime import date
import json
from pathlib import Path
from evals.hw2.calibration import CAL,read,write
from evals.hw2.scorers import score,aggregate
from evals.hw2.judge.evaluator import evaluate
from hw2.retrieval import ROOT,digest


def ready(directory):
    receipt=read(directory/'collection_receipt.json')
    if digest(directory/'references.json')!=receipt['references_sha256'] or digest(directory/'manifest.json')!=receipt['manifest_sha256']:
        raise ValueError('Collected references or answer manifest changed')
    manifest=read(directory/'manifest.json');human=read(CAL/'human_reviews.json')
    by_id={h['case_id']:h for h in human}
    if len(by_id)!=len(human) or set(by_id)!={m['case_id'] for m in manifest}: raise ValueError('Human review IDs do not match complete answer collection')
    missing=[]
    for m in manifest:
        h=by_id[m['case_id']]
        if h['overall'] not in ('pass','fail') or not h['reviewer'] or not h['reviewed_on']: missing.append(m['case_id']);continue
        date.fromisoformat(h['reviewed_on'])
        if digest(ROOT/m['answer_log'])!=h['answer_log_sha256'] or digest(directory/(m['case_id']+'_blind.json'))!=h['blind_sha256']: raise ValueError('Answer changed after human review')
    if missing: raise ValueError('Machine verdicts withheld until human review: '+', '.join(missing))
    return manifest,by_id


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--check-ready',action='store_true');args=parser.parse_args()
    directory=ROOT/read(CAL/'registry.json')['active_run']
    manifest,human=ready(directory)
    if args.check_ready: print('Human review complete; scoring can run.');return
    output=directory/'machine_scores_v1.json'
    if output.exists(): raise FileExistsError('Preserve previous scores; use a new scoring revision')
    refs={r['case_id']:r for r in read(directory/'references.json')};reports=[]
    for m in manifest:
        r=read(ROOT/m['answer_log']);ref=refs[m['case_id']]
        if r['question']!=ref['question'] or r['filters']!=ref['scope']:
            raise ValueError('Reference/runtime question or scope mismatch')
        deterministic=score(r,ref)
        judged=evaluate(r,ref)
        reports.append(dict(case_id=m['case_id'],answer_sha256=m['answer_log_sha256'],deterministic=deterministic,judge=judged,human=human[m['case_id']]['overall']))
    report=dict(items=reports,summary=aggregate(reports),human_reviews_sha256=digest(CAL/'human_reviews.json'),
                references_sha256=digest(directory/'references.json'),scorers_sha256=digest(ROOT/'evals/hw2/scorers.py'))
    write(output,report)
    print(json.dumps(report['summary'],ensure_ascii=False,indent=2))

if __name__=='__main__': main()

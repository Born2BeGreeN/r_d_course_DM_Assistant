"""Score a completed blind human calibration round; refuse premature machine reveal."""
import argparse
from datetime import date
from evals.hw2.calibration import CAL,read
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
    if args.check_ready:
        ready(directory)
        print('Human review complete; scoring can run.')
        return 0
    from evals.hw2.calibrate_v4 import main as calibrate
    return calibrate()

if __name__=='__main__': raise SystemExit(main())

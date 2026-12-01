"""Compare measured development runs, holding questions/retrieval/references fixed."""
import argparse
from datetime import datetime,timezone
from pathlib import Path
import uuid
from hw2.retrieval import ROOT,digest
from evals.hw2.calibration import read,write
from evals.hw2.scorers import score


def inspect(path,refs):
    report=read(path);items=report['items'];totals=dict(calls=0,input_tokens=0,output_tokens=0)
    if len(items)!=14 or len({x['case_id'] for x in items})!=14:raise ValueError('Expected 14 development cases')
    for x in items:
        answer=read(ROOT/x['answer_log'])
        if digest(ROOT/x['answer_log'])!=x['answer_sha256']:raise ValueError('Answer changed')
        if score(answer,refs[x['case_id']])!=x['deterministic']:raise ValueError('Deterministic score changed')
        for c in answer['calls']:
            b=c['budget'];r=c['response'];totals['calls']+=1
            if b['input_upper_bound']+b['output_reserved']>b['window']:raise ValueError('Budget overflow')
            if r['usage']['input_tokens']>b['input_upper_bound']:raise ValueError('Telemetry exceeds bound')
            for side in ('input','output'):totals[side+'_tokens']+=r['usage'][side+'_tokens']
    return report,dict(totals,wall_seconds=report['wall_seconds'],external_api_usd=0,compute_cost='unmeasured, not free')


def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('baseline');ap.add_argument('candidates',nargs='+');args=ap.parse_args()
    registry=read(ROOT/'evals/hw2/judge_calibration/registry.json')
    refs={r['case_id']:r for r in read(ROOT/registry['active_run']/'references.json')}
    paths=[ROOT/args.baseline]+[ROOT/p for p in args.candidates]
    inspected=[inspect(p,refs) for p in paths];baseline=inspected[0][0]
    reference={x['case_id']:x for x in baseline['items']};runs=[]
    for path,(r,cost) in zip(paths,inspected):
        for key in ('index_id','registry_sha256','strategy_sha256','reference_sha256'):
            if r[key]!=baseline[key]:raise ValueError('Comparison fingerprint mismatch: '+key)
        diffs=[]
        for x in r['items']:
            old=reference[x['case_id']];a=read(ROOT/old['answer_log']);b=read(ROOT/x['answer_log'])
            if (a['question'],a['filters'])!=(b['question'],b['filters']):raise ValueError('Question/scope changed')
            if [v['chunk_id'] for v in a['retrieval']['results']]!=[v['chunk_id'] for v in b['retrieval']['results']]:raise ValueError('Retrieval candidates changed')
            diffs.append(dict(case_id=x['case_id'],before=old['deterministic']['facts']['found'],after=x['deterministic']['facts']['found'],
                              required=x['deterministic']['facts']['required'],baseline_answer=old['answer_log'],candidate_answer=x['answer_log']))
        runs.append(dict(report=path.relative_to(ROOT).as_posix(),report_sha256=digest(path),variant=r['variant'],
                         evidence_cap=read(ROOT/r['items'][0]['answer_log'])['packing']['evidence_cap'],metrics=r['metrics'],cost=cost,differences=diffs))
    eligible=[r for r in runs[1:] if r['metrics']['execution_errors']==r['metrics']['structural_errors']==0
        and r['metrics']['false_answers']==0 and r['metrics']['correct_abstentions']==2
        and r['metrics']['answerable_coverage']>=baseline['metrics']['answerable_coverage']
        and r['metrics']['found_facts']>baseline['metrics']['found_facts']]
    selected=max(eligible,key=lambda r:(r['metrics']['found_facts'],-r['evidence_cap'])) if eligible else None
    out=ROOT/'results/hw2/development'/('comparison_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ_')+uuid.uuid4().hex[:8]+'.json')
    write(out,dict(runs=runs,selected=selected['report'] if selected else None,
        selection_rule='Zero execution/structural errors, 2/2 correct negative controls, no coverage regression; maximize exact fact matches, tie favors smaller cap. Development selection only, no threshold relaxation.',
        thresholds_sha256=digest(ROOT/'evals/hw2/policies/thresholds_v1.json'),
        limitations='Exact phrase matches and locator coverage are not semantic correctness. New answers have no inherited human verdicts. Held-out not used.'))
    print(out);print('Selected:',selected['report'] if selected else None)

if __name__=='__main__':main()

"""Repeat independent inference on the same reviewed calibration answers."""
from datetime import datetime,timezone
import json
from time import perf_counter
import uuid
from evals.hw2.calibration import CAL,read,write
from evals.hw2.score_calibration import ready
from evals.hw2.judge.binary_v3 import evaluate
from hw2.retrieval import ROOT,digest


def comparison(items):
    table={h:{m:0 for m in ('pass','fail')} for h in ('pass','fail')};errors=[];disagreements=[];equal=0
    for r in items:
        j=r['judge'];h=r['human']
        if j['status']!='ok': errors.append(r['case_id']);continue
        table[h][j['verdict']]+=1
        if h==j['verdict']: equal+=1
        else: disagreements.append(dict(case_id=r['case_id'],human=h,judge=j['verdict'],reason=j['reason']))
    return dict(equal_binary_verdicts=equal,N=len(items),agreement=equal/len(items) if items else None,
        confusion_rows_human_columns_judge=table,eval_error_ids=errors,disagreements=disagreements,
        denominator_policy='All reviewed answers, including eval errors; 2x2 excludes non-binary errors listed separately.')


def main():
    source=ROOT/read(CAL/'registry.json')['active_run'];manifest,human=ready(source)
    if len(manifest)<10: raise ValueError('At least ten actual human reviews required')
    refs={r['case_id']:r for r in read(source/'references.json')}
    output=ROOT/'results/hw2/calibration_v3'/(datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ_')+uuid.uuid4().hex[:8]);output.mkdir(parents=True)
    start=perf_counter();items=[]
    for m in manifest:
        result=read(ROOT/m['answer_log']);ref=refs[m['case_id']]
        assert result['question']==ref['question'] and result['filters']==ref['scope']
        judged=evaluate(result,ref)  # No human record in the inference arguments.
        items.append(dict(case_id=m['case_id'],answer_log=m['answer_log'],answer_sha256=digest(ROOT/m['answer_log']),judge=judged,human=human[m['case_id']]['overall']))
        write(output/'partial.json',items)
        print(f'Independent local judge: {len(items)}/{len(manifest)}',flush=True)
    calls=[c for r in items for c in r['judge']['calls'] if c.get('response')]
    report=dict(items=items,comparison=comparison(items),human_reviews_sha256=digest(CAL/'human_reviews.json'),references_sha256=digest(source/'references.json'),
        source_manifest_sha256=digest(source/'manifest.json'),judge_version='binary_v3',
        interpretation='v3 payload deduplication with unchanged v2 binary rubric on the SAME calibration set; tuning/resubstitution, NOT independent validation. No human verdict is sent to the model.',
        shared_model_bias='Answerer and judge both use qwen2.5:3b; correlated errors are possible.',
        costs=dict(external_api_usd=0,local_wall_seconds=perf_counter()-start,judge_calls=len(calls),
            judge_input_tokens=sum(c['response']['usage']['input_tokens'] or 0 for c in calls),
            judge_output_tokens=sum(c['response']['usage']['output_tokens'] or 0 for c in calls),
            answer_generation_calls=0,embedding_calls=0,compute_monetary_cost=None,compute_note='Local electricity/hardware time is not free; no energy or currency measurement available.'))
    write(output/'report.json',report)
    print(json.dumps(dict(report_path=str(output/'report.json'),comparison=report['comparison'],costs=report['costs']),ensure_ascii=False,indent=2))

if __name__=='__main__':
    import argparse
    parser = argparse.ArgumentParser(description='Historical Qwen2.5 calibration v3 replay')
    parser.add_argument('--historical-replay', required=True, action='store_true')
    parser.parse_args()
    main()

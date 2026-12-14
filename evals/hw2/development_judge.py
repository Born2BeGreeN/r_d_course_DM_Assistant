"""Apply the active Qwen3 judges to stored development answers."""
import argparse
from datetime import datetime,timezone
from time import perf_counter
import uuid
from hw2.retrieval import ROOT,digest
from evals.hw2.calibration import CAL,read,write
from evals.hw2.judge.binary_v4 import MODEL, MODEL_DIGEST, evaluate as binary
from evals.hw2.judge.faithfulness_v2 import evaluate as faithful


def main():
    ap=argparse.ArgumentParser(description=__doc__);ap.add_argument('report');args=ap.parse_args()
    source=ROOT/args.report;report=read(source)
    registry=read(CAL/'registry.json');refs={r['case_id']:r for r in read(ROOT/registry['active_run']/'references.json')}
    if report['kind']!='development_tuning_not_held_out':raise ValueError('Development only')
    out=source.parent/('judge_'+datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ_')+uuid.uuid4().hex[:8]+'.json')
    judged=dict(source_report_sha256=digest(source),items=[],human_review_status='not_reviewed_new_answers',
        model=MODEL, model_digest=MODEL_DIGEST, judge_version='binary_v4', think=False,
        note='Development judge outputs are model assessments. Human calibration applies to its original frozen answers.')
    start=perf_counter()
    for item in report['items']:
        if digest(ROOT/item['answer_log'])!=item['answer_sha256']:raise ValueError('Answer trace changed')
        result=read(ROOT/item['answer_log']);ref=refs[item['case_id']]
        judged['items'].append(dict(case_id=item['case_id'],binary=binary(result,ref),faithfulness=faithful(result,active=True)))
        write(out,judged);print('Development judge',len(judged['items']),'/',len(report['items']),flush=True)
    items=judged['items']
    judged.update(wall_seconds=perf_counter()-start,external_api_usd=0,
        binary_passes=sum(i['binary'].get('verdict')=='pass' for i in items),
        supported=sum(i['faithfulness'].get('supported',0) for i in items),
        assessed=sum(i['faithfulness'].get('assessed',0) for i in items),
        eval_errors=sum(i['binary']['status']!='ok' or i['faithfulness']['status']!='ok' for i in items))
    write(out,judged);print(out)
    if judged['eval_errors']:raise SystemExit(2)

if __name__=='__main__':main()

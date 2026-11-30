"""Versioned end-to-end gate. Exit 0 pass, 1 quality fail, 2 blocked/incomplete."""
import argparse
from datetime import datetime,timezone
import hashlib
import json
from pathlib import Path
from time import perf_counter
import uuid
from hw2.retrieval import ROOT,DATA,digest,encoded,fingerprint
from hw2.answer_runtime import RuntimeQuestion,invoke
from hw2.answer_set import validate,lines,DIRECTORY
from evals.hw2.calibration import read,write,CAL
from evals.hw2.scorers import score,structure
from evals.hw2.judge.binary_v2 import evaluate as binary_evaluate,MODEL,MODEL_DIGEST
from evals.hw2.judge.evaluator import request,atomize_checked,Atoms,Support
from src.ollama import OllamaProvider,OllamaConfig
from src.providers import Sampling

POLICY=ROOT/'evals/hw2/policies/thresholds_v1.json'
BINDING=ROOT/'evals/hw2/policies/run_protocol_v2.json'


def fraction(n,d): return n/d if d else None


def faithfulness(result):
    report=dict(status='eval_error',version='atomic_v1_faithfulness_v1',calls=[],supported=0,assessed=0,rate=None)
    provider=None
    try:
        if not structure(result)['valid']: raise ValueError('Invalid structural citations or supplied context')
        claims=result['claims']
        if not claims:
            report['status']='ok';return report
        provider=OllamaProvider(OllamaConfig(model=MODEL,context_size=8192,timeout_s=180,sampling=Sampling(0,.9,1024)))
        runtime=provider.runtime();report['runtime']=runtime
        if not runtime.get('ready') or runtime.get('model',{}).get('digest')!=MODEL_DIGEST: raise ValueError('Faithfulness judge missing/digest mismatch')
        parsed=request(provider,'atomic',dict(claims=[dict(parent_id=i,text=c['text']) for i,c in enumerate(claims,1)]),Atoms,report['calls'])
        units=atomize_checked(claims,parsed);by_id={r['chunk_id']:r for r in result['packed_context']};verdicts=[]
        for unit in units:
            parent=claims[unit['parent_id']-1];row=by_id[unit['chunk_id']]
            evidence=dict(chunk_id=row['chunk_id'],document_id=row['document_id'],version=row['version'],cited_span=parent['supporting_span'],packed_chunk_text=row['text'],sections=row['sections'],pages=row['pages'])
            verdict=request(provider,'faithfulness',dict(question=result['question'],scope=result['filters'],claim=unit['text'],cited_evidence=evidence),Support,report['calls'])
            verdicts.append(dict(unit,**verdict.model_dump()))
        supported=sum(v['status']=='supported' for v in verdicts)
        report.update(status='ok',claims=verdicts,supported=supported,assessed=len(verdicts),rate=fraction(supported,len(verdicts)))
    except Exception as exc: report['error']=f'{type(exc).__name__}: {exc}'
    finally:
        if provider is not None: provider.close()
    return report


def retrieval_score(result,reference):
    hits=result['retrieval']['results']
    if len(hits)>5: raise ValueError('Retrieval top_k differs from protocol')
    if any(any(r.get(k)!=v for k,v in result['filters'].items()) for r in hits):
        raise ValueError('Retrieval candidate outside explicit user scope')
    ids={r['chunk_id'] for r in hits};facts=[]
    for fact in reference['essential_facts']:
        found=bool(fact['evidence']) and all(ids.intersection(e['alternative_chunk_ids']) for e in fact['evidence'])
        facts.append(dict(fact_id=fact['fact_id'],found=bool(found)))
    return dict(found=sum(f['found'] for f in facts),required=len(facts),items=facts,returned_ids=sorted(ids))


def metrics(items,rows,calibration):
    required=sum(len(r['essential_facts']) for r in rows if r['expected_answerability']=='answerable')
    answerable=sum(r['expected_answerability']=='answerable' for r in rows);unanswerable=len(rows)-answerable
    valid=[x for x in items if 'deterministic' in x]
    ds=[x['deterministic'] for x in valid]
    supported=sum(x.get('faithfulness',{}).get('supported',0) for x in valid if x.get('faithfulness',{}).get('status')=='ok')
    assessed=sum(x.get('faithfulness',{}).get('assessed',0) for x in valid if x.get('faithfulness',{}).get('status')=='ok')
    cite_total=sum(x['structural']['total_citations'] for x in ds)
    cite_valid=sum(x['structural']['valid_citations'] for x in ds if x['structural']['valid'])
    complete=sum(x.get('binary',{}).get('status')=='ok' and x.get('faithfulness',{}).get('status')=='ok' for x in valid)
    return dict(questions=len(rows),generated_records=sum('answer_log' in x for x in items),scored_records=complete,
        answerable=answerable,unanswerable=unanswerable,
        binary_answer_quality=sum(x.get('binary',{}).get('verdict')=='pass' for x in valid)/len(rows) if rows else None,
        essential_fact_match=fraction(sum(x['facts']['found'] for x in ds),required),
        expected_citation_coverage=fraction(sum(x['citations']['found'] for x in ds),required),
        retrieval_recall_at_5=fraction(sum(x.get('retrieval',{}).get('found',0) for x in valid),required),
        answerable_coverage=fraction(sum(x['answerable_covered'] for x in ds),answerable),
        wrong_abstention_rate=fraction(sum(x['wrong_abstention'] for x in ds),answerable),
        correct_abstention_rate=fraction(sum(x['correct_abstention'] for x in ds),unanswerable),
        faithfulness=fraction(supported,assessed),supported_claims=supported,assessed_claims=assessed,
        citation_validity=fraction(cite_valid,cite_total),
        answer_execution_errors=sum('error' in x for x in items)+sum(x['execution_error'] for x in ds),
        judge_eval_errors=sum(x.get('binary',{}).get('status')!='ok' or x.get('faithfulness',{}).get('status')!='ok' for x in valid),
        calibration_reviewed_answers=calibration['comparison']['N'],calibration_agreement=calibration['comparison']['agreement'],
        calibration_eval_errors=len(calibration['comparison']['eval_error_ids']))


def grade(m,policy):
    quality=[];infrastructure=[]
    for key in ('questions','answerable','unanswerable'):
        if m.get(key)!=policy['expected'][key]: infrastructure.append(f'{key}: expected {policy["expected"][key]}, got {m.get(key)}')
    for key in ('generated_records','scored_records'):
        if m.get(key)!=policy['expected']['questions']: infrastructure.append(f'{key}: incomplete ({m.get(key)}/{policy["expected"]["questions"]})')
    for key,bound in policy['minimum'].items():
        if m.get(key) is None or m[key]<bound: quality.append(dict(metric=key,observed=m.get(key),minimum=bound))
    for key,bound in policy['maximum'].items():
        if m.get(key) is None or m[key]>bound:
            target=quality if key=='wrong_abstention_rate' else infrastructure
            target.append(dict(metric=key,observed=m.get(key),maximum=bound))
    return dict(passed=not quality and not infrastructure,grade_failures=quality,infrastructure_failures=infrastructure,
                exit_code=2 if infrastructure else (1 if quality else 0))


def preflight():
    errors=[];policy=read(POLICY);binding=read(BINDING)
    for p,h in binding['files'].items():
        if digest(ROOT/p)!=h: errors.append(f'Protocol file changed: {p}')
    rows=lines(DIRECTORY/'candidates.jsonl')
    try:
        validation=validate(rows)
        errors+=['Missing human review: '+i for i in validation['pending_review_ids']]
        errors+=validation['blockers']
    except Exception as exc: errors.append(f'Dataset validation: {exc}')
    freeze_path=DIRECTORY/'freeze.json';runtime_path=DIRECTORY/'runtime.jsonl'
    frozen=None
    if not freeze_path.exists(): errors.append('Missing reviewed dataset freeze.json')
    elif not runtime_path.exists(): errors.append('Missing frozen runtime.jsonl')
    else:
        frozen=read(freeze_path)
        if frozen['dataset_sha256']!=digest(DIRECTORY/'candidates.jsonl'): errors.append('Dataset hash differs from reviewed freeze')
        if frozen['index_id']!=fingerprint()[0]: errors.append('Runtime index differs from reviewed freeze')
        for group in ('prompt_hashes','code_hashes','calibration_files'):
            for p,h in frozen[group].items():
                if digest(ROOT/p)!=h: errors.append(f'Frozen {group} changed: {p}')
        from hw2.answer import STRATEGY,MODEL as ANSWER_MODEL,MODEL_DIGEST as ANSWER_DIGEST
        if frozen['strategy_file_sha256']!=digest(STRATEGY): errors.append('Frozen strategy changed')
        if frozen['answer_model']!=ANSWER_MODEL or frozen['answer_model_digest']!=ANSWER_DIGEST: errors.append('Frozen answer model changed')
        if frozen['strategy']['top_k']!=5: errors.append('Frozen top_k must be 5')
        runtime=lines(runtime_path)
        if runtime!=[dict(question_id=r['question_id'],runtime=r['runtime']) for r in rows]: errors.append('Runtime export differs from reviewed question/scope')
    calibration=read(ROOT/binding['calibration_report'])
    if calibration['human_reviews_sha256']!=digest(CAL/'human_reviews.json'): errors.append('Calibration human reviews changed')
    from evals.hw2.score_calibration import ready
    try:
        manifest,_=ready(ROOT/read(CAL/'registry.json')['active_run'])
        if len(manifest)<10: errors.append('Fewer than ten reviewed calibration answers')
    except Exception as exc: errors.append(f'Calibration review validation: {exc}')
    if len(rows)!=policy['expected']['questions']: errors.append('Unexpected question count')
    return rows,policy,binding,frozen,calibration,errors


def costs(items,wall):
    totals=dict(answer_calls=0,answer_input_tokens=0,answer_output_tokens=0,judge_calls=0,judge_input_tokens=0,judge_output_tokens=0,answer_model_seconds=0,judge_model_seconds=0)
    for item in items:
        groups=[]
        if 'answer_log' in item: groups.append(('answer',read(ROOT/item['answer_log']).get('calls',[])))
        for name in ('binary','faithfulness'): groups.append(('judge',item.get(name,{}).get('calls',[])))
        for kind,calls in groups:
            for call in calls:
                r=call.get('response')
                if not r: continue
                totals[kind+'_calls']+=1
                for token in ('input','output'): totals[kind+'_'+token+'_tokens']+=r['usage'].get(token+'_tokens') or 0
                totals[kind+'_model_seconds']+=r.get('duration_s',0)
    return dict(external_api_usd=0,local_wall_seconds=wall,**totals,compute_monetary_cost=None,
        note='Local compute is not free; energy/hardware pricing unmeasured. No paid profile. No one-off embeddings included unless index rebuild occurred; retrieval/build wall time is included in total wall time.')


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.parse_args()
    start=perf_counter();directory=ROOT/'results/hw2/e2e_v2'/(datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ_')+uuid.uuid4().hex[:8]);directory.mkdir(parents=True)
    report=dict(protocol='e2e_v2',started_at=datetime.now(timezone.utc).isoformat(),items=[],status='incomplete')
    try:
        rows,policy,binding,frozen,calibration,errors=preflight()
        report.update(thresholds=policy,thresholds_sha256=digest(POLICY),binding=binding,freeze=frozen,
            dataset_sha256=digest(DIRECTORY/'candidates.jsonl'),runner_sha256=digest(Path(__file__)))
        report['run_fingerprint']=hashlib.sha256(encoded(dict(protocol=binding,dataset_sha256=report['dataset_sha256'],
            runner_sha256=report['runner_sha256'],freeze=frozen))).hexdigest()
        if errors:
            report.update(status='blocked',missing_or_invalid_prerequisites=errors,grade_failures=[],infrastructure_failures=errors,
                          metrics=None,expected_questions=policy['expected']['questions'],generated_answers=0,exit_code=2)
        else:
            # Read only the projected runtime export for generation. Join gold AFTER generation.
            references={r['question_id']:r for r in rows}
            for record in lines(DIRECTORY/'runtime.jsonl'):
                item=dict(question_id=record['question_id'])
                tick=perf_counter()
                try:
                    result,path=invoke(RuntimeQuestion.from_dict(record['runtime']))
                    item.update(answer_log=path.relative_to(ROOT).as_posix(),answer_sha256=digest(path),generation_wall_seconds=perf_counter()-tick)
                    ref=references[record['question_id']]
                    item.update(reference=ref,deterministic=score(result,ref),retrieval=retrieval_score(result,ref),
                                binary=binary_evaluate(result,ref),faithfulness=faithfulness(result))
                except Exception as exc: item['error']=f'{type(exc).__name__}: {exc}'
                report['items'].append(item);write(directory/'partial.json',report)
            m=metrics(report['items'],rows,calibration);g=grade(m,policy)
            report.update(metrics=m,**g,status='passed' if g['passed'] else ('incomplete' if g['infrastructure_failures'] else 'grade_failed'))
    except Exception as exc:
        report.update(status='blocked',infrastructure_failures=[f'{type(exc).__name__}: {exc}'],grade_failures=[],metrics=None,exit_code=2)
    report['costs']=costs(report['items'],perf_counter()-start)
    write(directory/'report.json',report)
    print(json.dumps(dict(report=str(directory/'report.json'),status=report['status'],metrics=report.get('metrics'),grade_failures=report['grade_failures'],infrastructure_failures=report['infrastructure_failures'],costs=report['costs']),ensure_ascii=False,indent=2))
    return report['exit_code']

if __name__=='__main__': raise SystemExit(main())

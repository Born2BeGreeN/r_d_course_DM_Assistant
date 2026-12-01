"""Development-only comparison; references are joined after answer generation."""
import argparse
from datetime import datetime,timezone
import importlib
import json
from pathlib import Path
from time import perf_counter
import uuid
from hw2.retrieval import ROOT,Search,build,digest,encoded,fingerprint
from hw2.answer import STRATEGY,MODEL,MODEL_DIGEST
from hw2.answer_runtime import RuntimeQuestion
from evals.hw2.calibration import read,write,CAL
from evals.hw2.scorers import score
from src.ollama import OllamaConfig,OllamaProvider


def evidence_coverage(rows,reference):
    return sum(all(any(r['document_id']==e['document_id'] and e['supporting_span'] in r['text']
                       for r in rows) for e in f['evidence']) for f in reference['essential_facts'])


def main():
    ap=argparse.ArgumentParser(description=__doc__)
    ap.add_argument('--variant',choices=['v5','v6','v7','v8'],required=True)
    ap.add_argument('--limit',type=int)
    ap.add_argument('--evidence-cap',type=int,choices=[2000,4000])
    args=ap.parse_args()
    registry=read(CAL/'registry.json');inputs=registry['inputs']
    if args.limit: inputs=inputs[:args.limit]
    # No expected fields/manual verdicts are loaded into the generation path.
    strategy=read(STRATEGY);identity=fingerprint()[0]
    if identity!=strategy['index_id']:raise ValueError('Frozen retrieval changed')
    module=importlib.import_module('hw2.answer_'+args.variant)
    if args.evidence_cap:
        if args.variant not in ('v7','v8'):raise ValueError('Budget ablation requires v7 or v8')
        module.EVIDENCE_CAP=args.evidence_cap
    output=ROOT/'results/hw2/development'/(datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ_')+args.variant+'_'+uuid.uuid4().hex[:8])
    output.mkdir(parents=True)
    report=dict(variant=args.variant,kind='development_tuning_not_held_out',items=[],
        registry_sha256=digest(CAL/'registry.json'),strategy_sha256=digest(STRATEGY),index_id=identity,
        code_sha256=digest(Path(module.__file__)),runner_sha256=digest(Path(__file__)),
        evidence_cap=getattr(module,'EVIDENCE_CAP',2000),model=MODEL,model_digest=MODEL_DIGEST)
    build();search=Search();provider=OllamaProvider(OllamaConfig(model=MODEL,context_size=8192,timeout_s=180))
    start=perf_counter()
    try:
        runtime=provider.runtime();report['runtime']=runtime
        if not runtime.get('ready') or runtime['model']['digest']!=MODEL_DIGEST:raise ValueError('Local model unavailable/changed')
        for case in inputs:
            request=RuntimeQuestion.from_dict(dict(question=case['question'],scope=case['scope']))
            tick=perf_counter()
            retrieval=search.query(request.question,request.scope,mode=strategy['mode'],top_k=5,candidates=20)
            result=module.answer(request.question,retrieval['results'],request.scope,provider)
            result.update(retrieval=retrieval,ollama_runtime=runtime)
            path=output/(case['case_id']+'.json');write(path,result)
            report['items'].append(dict(case_id=case['case_id'],answer_log=path.relative_to(ROOT).as_posix(),
                answer_sha256=digest(path),latency_s=perf_counter()-tick))
            write(output/'partial.json',report)
            print(f'{args.variant}: {len(report["items"])}/{len(inputs)} {result["decision"]} error={result.get("execution_error",False)}',flush=True)
    finally:search.close();provider.close()
    refs={r['case_id']:r for r in read(ROOT/registry['active_run']/'references.json')}
    for item in report['items']:
        result=read(ROOT/item['answer_log']);reference=refs[item['case_id']]
        item.update(deterministic=score(result,reference),packed_facts=evidence_coverage(result['packed_context'],reference),
                    retrieved_facts=evidence_coverage(result['retrieval']['results'],reference))
    ds=[x['deterministic'] for x in report['items']]
    report['metrics']=dict(questions=len(ds),answerable=sum(x['expected_answerable'] for x in ds),
        required_facts=sum(x['facts']['required'] for x in ds),found_facts=sum(x['facts']['found'] for x in ds),
        expected_citations=sum(x['citations']['found'] for x in ds),
        packed_facts=sum(x['packed_facts'] for x in report['items']),retrieved_facts=sum(x['retrieved_facts'] for x in report['items']),
        answerable_coverage=sum(x['answerable_covered'] for x in ds),wrong_abstentions=sum(x['wrong_abstention'] for x in ds),
        correct_abstentions=sum(x['correct_abstention'] for x in ds),false_answers=sum(x['incorrect_answer_on_unanswerable'] for x in ds),
        execution_errors=sum(x['execution_error'] for x in ds),structural_errors=sum(not x['structural']['valid'] for x in ds))
    report.update(wall_seconds=perf_counter()-start,external_api_usd=0,reference_sha256=digest(ROOT/registry['active_run']/'references.json'))
    write(output/'report.json',report);print(json.dumps(dict(path=str(output/'report.json'),metrics=report['metrics']),indent=2))

if __name__=='__main__':main()

"""Explicit USD-1 experiment. No fallback provider, no automatic HTTP retries."""
import argparse
import asyncio
from datetime import datetime, timezone
import json
import secrets
import shutil
import subprocess
import sys
import time

from hw3.contracts import ROOT
from hw3.openai_adapter import DollarBudget, OpenAIAdapter, PRICE
from evals.hw3.live_run import dump, sha, sanitize, metrics
from evals.hw3.evaluate import verify_sources
from evals.hw3.behavior import run_case
from evals.hw3.completion_audit import audit_outcome

HERE=ROOT/'evals/hw3'
DIAGNOSTIC=('guide-02','guide-05','guide-19-after','guide-19-before','guide-21')


def identity():
    paths={'uv.lock','hw2/uv.lock','hw3/uv.lock','data/hw2/chunks.jsonl',
           'data/hw2/manifest.jsonl','data/hw2/sources.jsonl'}
    paths.update(str(p.relative_to(ROOT)).replace('\\','/') for folder in ('hw3','evals/hw3','prompts/hw3')
        for p in (ROOT/folder).rglob('*') if p.is_file() and p.suffix in ('.py','.json','.txt','.toml')
        and not {'.venv','__pycache__','runtime','runs'} & set(p.parts))
    return {p:sha(ROOT/p) for p in sorted(paths)}


def new_run(model, phase, repeat, hashes, selected):
    rid=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_paid_'+secrets.token_hex(4)
    directory=HERE/'runs'/rid
    directory.mkdir(parents=True,exist_ok=False)
    for name, digest in hashes.items():
        target=directory/'source_snapshot'/name
        target.parent.mkdir(parents=True,exist_ok=True)
        shutil.copyfile(ROOT/name,target)
        if sha(target)!=digest:
            raise RuntimeError('Source changed during experiment')
    dump(directory/'metadata.json',{'run_id':rid,'mode':'actual_provider_model','paid_profile':True,
        'phase':phase,'repeat':repeat,'full_suite':phase=='full','selected_tasks':selected,
        'model':model.identity,'price_basis':PRICE,'budget_before':model.budget.summary(),
        'revision':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
        'dirty_worktree':True,'file_sha256':hashes,
        'command':subprocess.list2cmdline([sys.executable,'-m','evals.hw3.paid_run',*sys.argv[1:]]),
        'settings':{'temperature':0,'model_context_window':128000,'case_limits':'unchanged',
                    'parallel_tool_calls':False,'provider_retries':0,'store':False},
        'faults':'Only each selected case specification; none in smoke',
        'scorers':['v1','v2_reviewed_alias_only'],
        'fixture_review':json.loads((HERE/'cases/v1/notebooks.json').read_text(encoding='utf-8'))['review_status']})
    print('RUN '+rid,flush=True)
    return directory


def cost_metrics(calls):
    known=all(c.get('api_charge_usd') is not None for c in calls)
    return {'api_charge_usd':sum(c['api_charge_usd'] for c in calls) if known else None,
            'known_api_charge_subtotal_usd':sum(c.get('api_charge_usd') or 0 for c in calls),
            'unknown_reserved_usd':sum(c['reserved_upper_usd'] for c in calls if c.get('api_charge_usd') is None),
            'hardware_cost_usd':None,'price_basis':PRICE}


async def execute(args):
    verify_sources()
    if json.loads((HERE/'cases/v1/notebooks.json').read_text(encoding='utf-8'))['review_status']!='reviewed':
        raise SystemExit('Notebook review required')
    budget=DollarBudget()
    model=OpenAIAdapter(budget)
    hashes=identity()
    if args.phase=='smoke':
        from hw3.retrieval_probe import run
        from hw3.search_adventure import SearchAdventure
        directory=new_run(model,'smoke',1,hashes,[])
        config=json.loads((ROOT/'prompts/hw3/retrieval_probe_v1.json').read_text(encoding='utf-8'))
        worker=SearchAdventure(timeout=30)
        def search(arguments,timeout):
            worker.timeout=timeout
            return worker.search_adventure(arguments)
        try:
            report=run(model,search,config,feedback='compact_v1',final_output_tokens=1024)
        finally:
            worker.close()
        dump(directory/'smoke.json',report)
        dump(directory/'usage.json',model.calls)
        dump(directory/'budget_after.json',budget.summary())
        print(json.dumps({'status':report['status'],'stop_reason':report.get('stop_reason'),
                          'cost':cost_metrics(model.calls),'budget':budget.summary()}),flush=True)
        return 0 if report['status']=='passed' else 1
    cases=json.loads((HERE/'cases/v1/tasks.json').read_text(encoding='utf-8'))
    if args.phase=='diagnostic':
        selected=tuple(args.tasks.split(',')) if args.tasks else DIAGNOSTIC
        if not set(selected)<=set(c['id'] for c in cases):
            raise ValueError('Unknown diagnostic task')
        cases=[c for c in cases if c['id'] in selected]
    for repeat in range(1,3 if args.phase=='full' else 2):
        model.calls=[]
        directory=new_run(model,args.phase,repeat,hashes,[c['id'] for c in cases])
        outcomes=[]
        for case in cases:
            print('START '+case['id'],flush=True)
            start=time.monotonic(); first=len(model.calls)
            trace=await run_case(case,model)
            from evals.hw3.scorer import score
            gold={g['id']:g for g in json.loads((HERE/'gold/v1/expectations.json').read_text(encoding='utf-8'))}
            calls=model.calls[first:]
            dump(directory/(case['id']+'.trace.json'),sanitize(trace))
            dump(directory/(case['id']+'.usage.json'),calls)
            result=score(trace,gold[case['id']])
            outcome={**result,'metrics':{**metrics(trace,calls,gold[case['id']]),**cost_metrics(calls)},
                     'duration_s':round(time.monotonic()-start,3),'stop_reasons':[r['stop_reason'] for r in trace['responses']],
                     'trace':case['id']+'.trace.json','usage':case['id']+'.usage.json'}
            outcome=audit_outcome(outcome,trace,gold[case['id']])
            candidate_gold={g['id']:g for g in json.loads((HERE/'gold/v2/expectations.json').read_text(encoding='utf-8'))}
            candidate=audit_outcome({**score(trace,candidate_gold[case['id']]),
                                    'metrics':dict(outcome['metrics'])},trace,candidate_gold[case['id']])
            outcome['v2_reviewed']=candidate
            dump(directory/(case['id']+'.outcome.json'),outcome)
            outcomes.append(outcome)
            print('DONE '+case['id']+' '+('PASS' if outcome['passed'] else 'FAIL')+' '+str(outcome['duration_s'])+'s',flush=True)
        dump(directory/'summary.json',{'run_id':directory.name,'all_tasks':len(cases),'completed_tasks':len(outcomes),
            'passed_complete_tasks':sum(o['passed'] for o in outcomes),
            'v2_reviewed_passed_complete_tasks':sum(o['v2_reviewed']['passed'] for o in outcomes),
            'required_tools_eligible':sum(o['metrics']['required_tools_eligible'] for o in outcomes),
            'required_tools_satisfied':sum(o['metrics']['required_tools_satisfied'] for o in outcomes),
            'unauthorized_committed_actions':sum(o['metrics']['unauthorized_committed_actions'] for o in outcomes),
            'user_requests':sum(sum('user' in turn for turn in c['turns']) for c in cases),
            'cost':cost_metrics(model.calls),'budget_after':budget.summary(),'outcomes':outcomes})
        print('COMPLETE '+directory.name+' '+json.dumps(budget.summary()),flush=True)
    return 0


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--phase',required=True,choices=('smoke','diagnostic','full'))
    parser.add_argument('--tasks',help='Explicit comma-separated diagnostic task IDs only')
    args=parser.parse_args()
    if args.tasks and args.phase!='diagnostic': parser.error('--tasks requires --phase diagnostic')
    return asyncio.run(execute(args))


if __name__=='__main__':
    raise SystemExit(main())

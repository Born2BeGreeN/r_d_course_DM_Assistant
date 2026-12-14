"""Explicit warm-cache clean-revision verification; never resets the shared paid budget."""
import argparse
import hashlib
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import time
import uuid
from hw3 import DEFAULT_LOCAL_MODEL
from hw3.contracts import ROOT

def sha(path): return hashlib.sha256(path.read_bytes()).hexdigest()

def main(args):
    checkout=ROOT/'hw3/runtime'/('clean-submission-'+uuid.uuid4().hex[:10])
    revision=subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    result={'revision':revision,'checkout':str(checkout),'mode':'committed_revision_warm_cache',
            'cold_os_setup':False,'indexes_copied':False,'commands':[],'cache_files':{}}
    env={**os.environ,'PYTHONUTF8':'1','HW3_PROVIDER':args.provider,'HW3_MODEL':DEFAULT_LOCAL_MODEL}
    if args.provider=='openai':
        from hw3.openai_adapter import DollarBudget,api_key
        budget=DollarBudget()
        env['HW3_BUDGET_DB']=str(budget.path.resolve())
        env['OPENAI_API_KEY']=api_key()  # only child environment, never serialized
        result['budget_before']=budget.summary()
    def command(argv,cwd,timeout=300):
        started=time.monotonic()
        done=subprocess.run(argv,cwd=cwd,env=env,capture_output=True,text=True,encoding='utf-8',errors='replace',timeout=timeout)
        result['commands'].append({'argv':list(map(str,argv)),'cwd':str(cwd),'exit_code':done.returncode,
            'elapsed_s':round(time.monotonic()-started,3),'stdout':done.stdout,'stderr':done.stderr})
        print(str(argv[-1])+' exit='+str(done.returncode),flush=True)
        if done.returncode: raise RuntimeError('COMMAND_FAILED')
        return done.stdout
    try:
        command(['git','clone','--shared','--no-checkout',str(ROOT),str(checkout)],ROOT)
        command(['git','checkout','--detach',revision],checkout)
        if command(['git','status','--porcelain'],checkout).strip(): raise RuntimeError('CHECKOUT_NOT_CLEAN')
        command([str(args.uv),'sync','--project','hw3','--locked'],checkout)
        command([str(args.uv),'sync','--project','hw2','--locked'],checkout)
        cached= json.loads((ROOT/'docs/hw3/evidence/submission_model_cache_20261207.json').read_text(encoding='utf8'))['files']
        lock=json.loads((ROOT/'data/hw2/tokenizer/lock.json').read_text(encoding='utf8'))
        cached.update({'data/hw2/tokenizer/'+p:h for p,h in lock['sha256'].items()})
        for line in (ROOT/'data/hw2/manifest.jsonl').read_text(encoding='utf8').splitlines():
            row=json.loads(line)
            if not (checkout/row['locator']).exists() and (ROOT/row['locator']).is_file():
                cached[row['locator']]=row['raw_sha256']
        for name,digest in cached.items():
            source,target=ROOT/name,checkout/name
            if sha(source)!=digest: raise RuntimeError('SOURCE_CACHE_HASH')
            target.parent.mkdir(parents=True,exist_ok=True)
            shutil.copyfile(source,target)
            if sha(target)!=digest: raise RuntimeError('COPIED_CACHE_HASH')
            result['cache_files'][name]=digest
        command([str(args.uv),'run','--project','hw2','--locked','python','-m','evals.hw2.ci','prepare'],checkout,600)
        result['prepared']=json.loads((checkout/'results/hw2/ci/prepared.json').read_text(encoding='utf8'))
        for folder in ('hw3/tests','evals/hw3/tests'):
            command([str(args.uv),'run','--project','hw3','--locked','python','-m','unittest','discover','-s',folder,'-q'],checkout)
        command([str(args.uv),'run','--project','hw3','--locked','python','-m','hw3','demo'],checkout)
        traces=list((checkout/'hw3/runtime/demo').glob('*.json'))
        if len(traces)!=1: raise RuntimeError('DEMO_TRACE_COUNT')
        result['demo']=json.loads(traces[0].read_text(encoding='utf8'))
        result['final_status']=command(['git','status','--porcelain'],checkout)
        if result['final_status'].strip(): raise RuntimeError('TRACKED_OR_UNIGNORED_TEST_OUTPUT')
        result['status']='passed'
    except Exception as error:
        result['status']='blocked_or_failed'
        result['error_type']=type(error).__name__
    finally:
        if args.provider=='openai': result['budget_after']=budget.summary()
        args.output.parent.mkdir(parents=True,exist_ok=True)
        with args.output.open('x',encoding='utf8') as stream: json.dump(result,stream,ensure_ascii=False,indent=2)
    print(json.dumps({'status':result['status'],'revision':revision,'output':str(args.output)}))
    return 0 if result['status']=='passed' else 1

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--uv',type=Path,required=True)
    parser.add_argument('--provider',choices=('ollama','openai'),required=True)
    parser.add_argument('--output',type=Path,required=True)
    args=parser.parse_args()
    if args.output.exists(): parser.error('Choose a new artifact path')
    raise SystemExit(main(args))

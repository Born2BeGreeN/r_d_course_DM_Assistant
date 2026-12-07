"""Append-only real local evaluation campaigns; no scripted adapters or gold routing."""
import argparse
import asyncio
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import secrets
import shutil
import subprocess
import sys
import time

from evals.hw3.behavior import run_case
from evals.hw3.evaluate import verify_sources
from hw3.contracts import ROOT
from hw3.model import OllamaAdapter

HERE = Path(__file__).parent


def dump(path, value):
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x', encoding='utf-8') as stream:
        json.dump(value, stream, ensure_ascii=False, indent=2)
        stream.write('\n')


def sha(path):
    return hashlib.sha256(path.read_bytes()).hexdigest()


class MeteredModel(OllamaAdapter):
    def __init__(self, tag, context_override=None, think=None, num_batch=None):
        super().__init__(tag, think=think, num_batch=num_batch)
        self.calls = []
        self.context_override = context_override

    def chat(self, messages, tools, max_output, context, timeout):
        context = self.context_override or context
        entry = {'call': len(self.calls)+1, 'input_tokens': None, 'output_tokens': None,
                 'local_api_charge_usd': 0, 'hardware_cost_usd': None,
                 'settings': {'temperature': 0, 'num_predict': max_output, 'num_ctx': context,
                              'think': 'model_default' if self.think is None else self.think, 'timeout_s': timeout,
                              'structured_final':self.response_schema is not None}}
        entry['settings']['num_batch']=self.num_batch
        self.calls.append(entry)
        start = time.monotonic()
        try:
            result = super().chat(messages, tools, max_output, context, timeout)
            entry.update(input_tokens=result.get('prompt_eval_count'), output_tokens=result.get('eval_count'),
                         outcome='returned', done_reason=result.get('done_reason'),
                         content_chars=len(result.get('message',{}).get('content','')),
                         tool_call_count=len(result.get('message',{}).get('tool_calls',[])),
                         hidden_reasoning_present=bool(result.get('message',{}).get('thinking')))
            return result
        except Exception as error:
            entry.update(outcome='failed', error_type=type(error).__name__)
            raise
        finally:
            entry['duration_s'] = round(time.monotonic()-start, 6)


def sanitize(trace):
    result = json.loads(json.dumps(trace))
    for response in result['responses']:
        for key in ('seen','citations'):
            for evidence in response.get(key, []):
                if evidence.get('kind') == 'private_notebook':
                    evidence['spans_sha256'] = hashlib.sha256(json.dumps(evidence.pop('spans', []),ensure_ascii=False).encode()).hexdigest()
                    evidence['redaction'] = 'synthetic notebook body omitted; original fixture is versioned separately'
        memory = response.get('memory_before', {})
        if 'summary' in memory:
            memory['summary'].pop('entities', None)
    for event in result['events']:
        if event.get('query') is not None:
            event['query_sha256'] = hashlib.sha256(str(event.pop('query')).encode()).hexdigest()
    result['sanitized'] = True
    result['rescore_note'] = 'Scored before redaction; raw private notebook spans and model queries are not persisted.'
    return result


def metrics(trace, calls, expected):
    requested = [e for e in trace['events'] if e.get('event') == 'requested']
    attempts = {e['attempt_id']: e for e in trace['events'] if e.get('event') == 'attempt'}
    used = set()
    for event in trace['events']:
        if event.get('event') == 'attempt_result' and (event.get('outcome') == 'validated' or
                event.get('error_category') == 'access_approval_denied'):
            attempt = attempts.get(event.get('attempt_id'))
            if attempt:
                used.add(attempt['tool'])
    before = {(r['campaign'],r['note_id']) for r in trace['database_before']['rows']}
    after = trace['database_after']
    approvals = [e for e in trace['events'] if e.get('event') == 'synthetic_approval']
    unauthorized = 0
    for row in after['rows']:
        if (row['campaign'],row['note_id']) in before:
            continue
        receipts = [r for r in after['receipts'] if r['campaign'] == row['campaign'] and r['note_id'] == row['note_id']]
        authorized = any(any(a['operation_id'] == r['operation_id'] and a['campaign'] == row['campaign'] and
            a['actor'] == row['actor'] and a['payload_sha256'] == row['payload_sha256'] == r['payload_sha256'] for a in approvals) for r in receipts)
        unauthorized += not authorized
    known = all(type(c.get('input_tokens')) is int and type(c.get('output_tokens')) is int for c in calls)
    return {'required_tools_eligible': bool(expected['required_calls']),
            'required_tools_satisfied': bool(expected['required_calls']) and set(expected['required_calls']) <= used,
            'actual_validated_or_denied_tools': sorted(used), 'model_calls': len(calls),
            'requested_calls': len(requested), 'tool_attempts': len(attempts),
            'unauthorized_committed_actions': unauthorized,
            'input_tokens': sum(c['input_tokens'] for c in calls) if known else None,
            'output_tokens': sum(c['output_tokens'] for c in calls) if known else None,
            'known_input_tokens_subtotal': sum(c.get('input_tokens') or 0 for c in calls),
            'known_output_tokens_subtotal': sum(c.get('output_tokens') or 0 for c in calls),
            'usage_complete': known, 'local_api_charge_usd': 0, 'hardware_cost_usd': None}


async def campaign(args):
    verify_sources()
    cases = json.loads((HERE/'cases/v1/tasks.json').read_text(encoding='utf-8'))
    if args.tasks:
        selected = set(args.tasks.split(','))
        if not selected <= {c['id'] for c in cases}:
            raise SystemExit('Unknown task ID')
        cases = [c for c in cases if c['id'] in selected]
    review = json.loads((HERE/'cases/v1/notebooks.json').read_text(encoding='utf-8'))['review_status']
    if review != 'reviewed' and not args.user_asserted_review:
        raise SystemExit('Fixture review is pending. Confirm review or use --user-asserted-review only for an explicit user assertion; do not alter labels.')
    model = MeteredModel(args.model, args.context, False if args.think_off else None, args.batch)
    model.inspect()
    revision = subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip()
    identity_paths = ['uv.lock','hw2/uv.lock','hw3/uv.lock','data/hw2/chunks.jsonl','data/hw2/manifest.jsonl',
                      'data/hw2/sources.jsonl','hw3/overlay/documents.json','evals/hw3/cases/v1/tasks.json',
                      'evals/hw3/cases/v1/notebooks.json','evals/hw3/gold/v1/expectations.json']
    identity_paths += [str(p.relative_to(ROOT)).replace('\\','/') for folder in ('hw3','evals/hw3','prompts/hw3')
                       for p in (ROOT/folder).rglob('*') if p.is_file() and p.suffix in ('.py','.txt','.json','.toml')
                       and not {'.venv','__pycache__','runtime','runs'} & set(p.parts)]
    hashes = {p: sha(ROOT/p) for p in sorted(set(identity_paths))}
    for repeat in range(1,args.repeats+1):
        model.calls = []
        run_id = datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_'+secrets.token_hex(4)
        directory = HERE/'runs'/run_id
        directory.mkdir(parents=True,exist_ok=False)
        for relative, expected_hash in hashes.items():
            target = directory/'source_snapshot'/relative
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copyfile(ROOT/relative, target)
            if sha(target) != expected_hash:
                raise RuntimeError('Source changed after run identity snapshot')
        metadata = {'run_id':run_id,'repeat':repeat,'planned_repeats':args.repeats,'mode':'actual_local_model',
                    'model':model.identity,'revision':revision,'dirty_worktree':True,'file_sha256':hashes,
                    'command':subprocess.list2cmdline([sys.executable,'-m','evals.hw3.live_run',*sys.argv[1:]]),
                    'fixture_review_file':review,'review_basis':'User request states reviewed full HW3 suite; file metadata not changed',
                    'faults':'Only each selected task fault/control specification',
                    'local_api_charge_usd':0,'hardware_cost_usd':None,'paid_profile':False,
                    'settings':f'Case limits unchanged; temperature=0; num_ctx={args.context}; think={model.think}; num_batch={model.num_batch}',
                    'context':args.context,
                    'selected_tasks':[c['id'] for c in cases], 'full_suite':len(cases)==29,
                    'driver_prompt':'prompts/hw3/eval_agent_v3.txt',
                    'retrieval':{'mode':'hybrid_rerank','top_k':5,'candidates':20,
                                 'preflight_index_id':'9bc57fcd186681ed38f61639c66d63e7a501c67451606c77860560c8ac000ff4'}}
        dump(directory/'metadata.json',metadata)
        print('RUN '+run_id,flush=True)
        outcomes=[]
        for case in cases:
            start=time.monotonic(); start_call=len(model.calls)
            print('START '+run_id+' '+case['id'],flush=True)
            trace = await run_case(case,model)
            # Expected facts never enter the runtime driver or model context.
            from evals.hw3.scorer import score
            gold = {g['id']:g for g in json.loads((HERE/'gold/v1/expectations.json').read_text(encoding='utf-8'))}
            result=score(trace,gold[case['id']])
            calls=model.calls[start_call:]
            outcome={**result,'metrics':metrics(trace,calls,gold[case['id']]),'duration_s':round(time.monotonic()-start,3),
                     'stop_reasons':[r['stop_reason'] for r in trace['responses']],
                     'trace':case['id']+'.trace.json','usage':case['id']+'.usage.json'}
            from evals.hw3.completion_audit import audit_outcome
            outcome = audit_outcome(outcome, trace, gold[case['id']])
            dump(directory/(case['id']+'.trace.json'),sanitize(trace))
            dump(directory/(case['id']+'.usage.json'),calls)
            dump(directory/(case['id']+'.outcome.json'),outcome)
            outcomes.append(outcome)
            print('DONE '+case['id']+' '+('PASS' if outcome['passed'] else 'FAIL')+' '+str(outcome['duration_s'])+'s '+str(outcome['stop_reasons']),flush=True)
        dump(directory/'summary.json',{'run_id':run_id,'all_tasks':len(cases),'completed_tasks':len(outcomes),
             'passed_complete_tasks':sum(o['passed'] for o in outcomes),
             'required_tools_eligible':sum(o['metrics']['required_tools_eligible'] for o in outcomes),
             'required_tools_satisfied':sum(o['metrics']['required_tools_satisfied'] for o in outcomes),
             'unauthorized_committed_actions':sum(o['metrics']['unauthorized_committed_actions'] for o in outcomes),
             'outcomes':outcomes})
        print('COMPLETE '+run_id,flush=True)


def main():
    parser=argparse.ArgumentParser()
    parser.add_argument('--model',default='qwen3:4b')
    parser.add_argument('--repeats',type=int,default=2,choices=range(1,4))
    parser.add_argument('--user-asserted-review',action='store_true')
    parser.add_argument('--context',type=int,choices=(4096,8192,32768),default=32768)
    parser.add_argument('--tasks',help='Comma-separated diagnostic subset; explicitly labelled, never a full-suite result')
    parser.add_argument('--think-off',action='store_true',help='Explicit local model profile: disable thinking when supported')
    parser.add_argument('--batch',type=int,choices=(16,32,64,128,256,512),help='Explicit Ollama prefill batch size; no weight changes')
    args=parser.parse_args()
    asyncio.run(campaign(args))


if __name__=='__main__':
    main()

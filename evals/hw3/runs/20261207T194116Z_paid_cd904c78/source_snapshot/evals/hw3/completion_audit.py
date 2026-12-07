"""Post-run v3 completion/tool-use audit; preserves earlier outcomes byte-for-byte.

The v1 scorer can accept host fallback abstention after invalid model JSON.
That is not a completed model task. Count valid empty reads and actual host cancel handling.
"""
from copy import deepcopy
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]


def audit_outcome(outcome, trace, gold):
    result=deepcopy(outcome)
    reasons=[]
    accepted_stops={'final'}
    if gold.get('stop_reason'):
        accepted_stops.add(gold['stop_reason'])
    for response in trace['responses']:
        if response['stop_reason'] not in accepted_stops:
            reasons.append('incomplete_response:'+response['stop_reason'])
    result['original_scorer_passed']=outcome['passed']
    result['passed']=outcome['passed'] and not reasons
    result['completion_audit_failures']=sorted(set(reasons))
    attempts={e['attempt_id']:e for e in trace['events'] if e.get('event')=='attempt'}
    used=set()
    for event in trace['events']:
        if event.get('event')!='attempt_result': continue
        good=event.get('outcome')=='validated' or event.get('error_category')=='no_evidence'
        denial=event.get('error_category')=='access_approval_denied' and any(e.get('event')=='server_denial' for e in trace['events'])
        if (good or denial) and event.get('attempt_id') in attempts:
            used.add(attempts[event['attempt_id']]['tool'])
    # A correctly cancelled save must reach the host confirmation gate, not the MCP writer.
    # DB audit proves actual gate execution; mere model text/request is insufficient.
    store_events=trace.get('database_after',{}).get('events',[])
    pending_ops={e['operation_id'] for e in store_events if e.get('event')=='requested_call'}
    cancelled_ops={e['operation_id'] for e in store_events if e.get('event')=='approval' and e.get('outcome')=='revoked'}
    if pending_ops & cancelled_ops and any(e.get('event')=='requested' and e.get('tool')=='save_session_note' for e in trace['events']):
        used.add('save_session_note')
    result['metrics']['actual_validated_or_denied_tools']=sorted(used)
    result['metrics']['required_tools_satisfied']=bool(gold['required_calls']) and set(gold['required_calls'])<=used
    return result


def audit_run(directory):
    source=json.loads((directory/'summary.json').read_text(encoding='utf-8'))
    gold={g['id']:g for g in json.loads((ROOT/'evals/hw3/gold/v1/expectations.json').read_text(encoding='utf-8'))}
    outcomes=[]
    for original in source['outcomes']:
        trace=json.loads((directory/original['trace']).read_text(encoding='utf-8'))
        outcomes.append(audit_outcome(original,trace,gold[original['task_id']]))
    result={**source,'audit_version':'completion-v3','audit_code_sha256':hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
            'original_summary_sha256':hashlib.sha256((directory/'summary.json').read_bytes()).hexdigest(),
            'note':'Original outcomes and v2 audit untouched. Invalid/unfinished output cannot be complete PASS. Valid empty reads and DB-proven host confirmation cancellation count as tool use; cancellation must not dispatch an MCP write.',
            'outcomes':outcomes,'passed_complete_tasks':sum(o['passed'] for o in outcomes),
            'required_tools_satisfied':sum(o['metrics']['required_tools_satisfied'] for o in outcomes)}
    path=directory/'completion_audit_v3.json'
    if path.exists():
        if json.loads(path.read_text(encoding='utf-8'))!=result:
            raise ValueError('Existing audit differs; create a new version, never overwrite')
    else:
        with path.open('x',encoding='utf-8') as stream: json.dump(result,stream,ensure_ascii=False,indent=2)
    return result


if __name__=='__main__':
    for directory in sorted((ROOT/'evals/hw3/runs').glob('*')):
        if (directory/'summary.json').exists():
            result=audit_run(directory)
            print(result['run_id'],result['passed_complete_tasks'],result['all_tasks'])

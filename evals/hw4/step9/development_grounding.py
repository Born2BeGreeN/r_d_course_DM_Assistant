"""Development-only candidate, excluded from gateway settings, comparison arms, and frozen cases."""
import asyncio
from datetime import datetime, timezone
from pathlib import Path
from unittest.mock import patch
from uuid import uuid4

from evals.hw4.step9.gateway_gate import DEV_QUESTION, HERE, ask_case, digest, evidence_on_wire, gateway, headers, observe, write
from hw4.http_contracts import AskResponse
from hw4.service import PublicLookupRuntime


GUIDANCE = ('When the supplied evidence identifies the subject and answers the question, state that fact '
            'with its evidence ID. Ask for clarification only when genuinely missing user input prevents '
            'an answer. If the evidence does not establish the requested fact, abstain.')
MISSING = 'За джерелом The Borrowed Echo Booth, у якій країні народилася Лета?'


async def absent_control(app,keys,client):
    with observe({'id':'dev-absent-birth-country'}) as seen:
        result = await client.post('/v1/ask',headers=headers(keys['public']),json={'mode':'public_lookup','question':MISSING})
    row = {'case_id':'dev-absent-birth-country','trace_id':result.headers.get('x-trace-id'),
           'http_status':result.status_code,'passed':False, 'hint_calls':seen['hint_calls']}
    if result.status_code==200 and seen['raw'] is not None:
        wire = AskResponse.model_validate(result.json()).model_dump()
        _, aligned = evidence_on_wire(seen['raw'],wire,app.state.sessions.search.corpus[1])
        row.update(wire_status=wire['status'], wire_sources_verified=aligned,
                   runtime_stop=seen['raw']['stop_reason'],source_count=len(wire['sources']),
                   passed=aligned and wire['status']=='abstain' and seen['raw']['stop_reason']=='final')
    return row


async def main():
    target = HERE/'gateway_runs'/(datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ')+'_dev_grounding_'+uuid4().hex[:8])
    target.mkdir(parents=True, exist_ok=False)
    print('RUN',target.relative_to(HERE).as_posix(),flush=True)
    report = {'kind':'development_only_real_provider', 'arm':'experiment_off', 'scope':'positive fruit fact and absent birth country',
              'general_proposed_instruction':GUIDANCE, 'src_sha256':digest(Path(__file__)), 'rows':[],
              'command':'.\\hw4\\.venv\\Scripts\\python.exe -m evals.hw4.step9.development_grounding',
              'status':'INCOMPLETE'}
    original = PublicLookupRuntime.system_messages

    async def with_candidate(runtime, context, catalog):
        system, metadata = await original(runtime,context,catalog)
        return [{**system,'content':system['content']+' '+GUIDANCE},metadata]

    code = 2
    try:
        async with gateway('off') as (app,keys,client):
            base = await absent_control(app,keys,client)
            report['unchanged_control'] = base
            write(target/'report.json',report)
        with patch.object(PublicLookupRuntime,'system_messages',with_candidate):
            for number in (1,2):
                async with gateway('off') as (app,keys,client):
                    report['model'] = app.state.sessions.model.identity
                    row = await ask_case('dev',{'id':'dev-sugared-fruit'},DEV_QUESTION,app,keys,client,{})
                    report['rows'].append({'repeat':number,**row})
                    missing = await absent_control(app,keys,client)
                    report['rows'].append({'repeat':number,**missing})
                    write(target/'report.json',report)
        code = int(not base['passed'] or not all(r['passed'] for r in report['rows']))
        report['status'] = 'PASS' if not code else 'FAIL'
    except Exception as error:
        report['blocker'] = type(error).__name__
    report['exit_code'] = code
    write(target/'report.json',report)
    print(report['status'],code,flush=True)
    return code


if __name__ == '__main__':
    raise SystemExit(asyncio.run(main()))

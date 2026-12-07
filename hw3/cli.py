"""Trusted terminal launcher for the shared runtime; no benchmark imports."""
import argparse
import asyncio
from datetime import date
import json
import os
from pathlib import Path
import secrets
import sys
import tempfile
import uuid

from hw3.contracts import ROOT
from hw3.runtime_agent import AgentRuntime
from hw3.notes_client import TrustedSession
from hw3.note_store import NoteStore
from hw3.search_adventure import SearchAdventure
from hw3.model import OllamaAdapter
from hw3.trace import sanitize


def model_for(args):
    if args.provider=='openai':
        from hw3.openai_adapter import OpenAIAdapter,DollarBudget
        return OpenAIAdapter(DollarBudget())
    model=OllamaAdapter(args.model)
    model.inspect()
    return model


def selected_provider():
    value=os.environ.get('HW3_PROVIDER')
    if value is None and (ROOT/'.env').is_file():
        for line in (ROOT/'.env').read_text(encoding='utf-8-sig').splitlines():
            name,separator,setting=line.strip().partition('=')
            if separator and name.strip()=='HW3_PROVIDER':
                value=setting.strip().strip('\"\'')
    return value or 'ollama'


async def session(args, database, *, demo=False):
    trusted=TrustedSession('synthetic-demo-dm' if demo else 'local-cli-dm',args.campaign,
                           database,secrets.token_bytes(32))
    store=NoteStore(database)
    if demo:
        fixture=json.loads((ROOT/'prompts/hw3/demo_note_v1.json').read_text(encoding='utf-8'))
        with store.connection() as db:
            db.execute('INSERT INTO hw3_notes VALUES(?,?,?,?,?)',
                       (trusted.campaign,fixture['note_id'],trusted.principal,fixture['title'],fixture['body']))
    native=SearchAdventure()
    try:
        runtime=AgentRuntime(model_for(args),native,trusted,store,session=uuid.uuid4().hex,as_of=args.as_of)
        print('HW3: shared runtime; native HW2/overlay + actual stdio MCP; writes require explicit terminal approval.')
        if demo:
            print('Synthetic campaign A; one initial fixture row; no default approval.')
        while True:
            request=args.question if args.question else input('DM> ')
            if request in ('/quit','/exit'):
                break
            if request=='/reset':
                runtime.reset(); print('Пам’ять і pending confirmation скинуто.'); continue
            if request=='/compact':
                runtime.compact(); print('Історію згорнуто.'); continue
            if request.startswith('/campaign '):
                runtime.switch_campaign(request.split(maxsplit=1)[1]); print('Кампанію змінено; пам’ять очищено.'); continue
            if request.startswith('/feedback '):
                _,response_id,style=request.split()
                runtime.feedback(response_id,style); print('Feedback застосовано до наступних відповідних відповідей.'); continue
            result=await runtime.answer(request)
            print(result['answer'])
            print('Response ID: '+result['response_id']+'; stop: '+result['stop_reason'])
            for citation in result['citations']:
                print(json.dumps({'document_id':citation['document_id'],'locator':citation['locator']},ensure_ascii=False))
            if args.question:
                break
        if args.output:
            trace={'mode':'shared_runtime_demo' if demo else 'shared_runtime_cli',
                   'model':runtime.model.identity,'responses':runtime.responses,'events':runtime.events}
            trace=sanitize(trace)
            if not demo:
                import hashlib
                for response in trace['responses']:
                    response['answer_sha256']=hashlib.sha256(response.pop('answer').encode()).hexdigest()
            args.output.parent.mkdir(parents=True,exist_ok=True)
            with args.output.open('x',encoding='utf-8') as stream:
                json.dump(trace,stream,ensure_ascii=False,indent=2)
            print('Sanitized trace: '+str(args.output))
        complete=bool(runtime.responses) and all(r['stop_reason']=='final' for r in runtime.responses)
        if demo:
            complete=complete and any(e['event']=='mcp_stdio_result' and e['status']=='ok' for e in runtime.events)
            complete=complete and any(c['kind']=='published_hw2' for r in runtime.responses for c in r['citations'])
        return 0 if complete else 1
    finally:
        native.close()


def main(argv=None, *, demo=False):
    if hasattr(sys.stdout,'reconfigure'): sys.stdout.reconfigure(encoding='utf-8')
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--provider',choices=('ollama','openai'),default=selected_provider())
    from hw3.demo import selected_model
    parser.add_argument('--model',default=selected_model(),help='Installed Ollama tag; paid profile is independently pinned')
    parser.add_argument('--campaign',choices=('A','B'),default='A' if demo else None,required=not demo)
    parser.add_argument('--as-of',default=date.today().isoformat())
    parser.add_argument('--question',default='Прочитай нотатку поточної кампанії та знайди у пригоді, що означає квадратна позначка Нелл Вей.' if demo else None)
    parser.add_argument('--output',type=Path)
    args=parser.parse_args(argv)
    if args.provider not in ('ollama','openai'): parser.error('Invalid HW3_PROVIDER')
    if demo and args.output is None:
        args.output=ROOT/'hw3/runtime/demo'/(uuid.uuid4().hex+'.json')
    date.fromisoformat(args.as_of)
    if args.output and args.output.exists(): parser.error('Choose a new output path; existing evidence is immutable.')
    if demo:
        if args.campaign!='A': parser.error('Synthetic demo uses campaign A only.')
        with tempfile.TemporaryDirectory(prefix='hw3-shared-demo-') as directory:
            return asyncio.run(session(args,Path(directory)/'notes.sqlite3',demo=True))
    (ROOT/'hw3/runtime').mkdir(parents=True,exist_ok=True)
    return asyncio.run(session(args,ROOT/'hw3/runtime/notebook.sqlite3'))

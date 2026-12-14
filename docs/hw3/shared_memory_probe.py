"""Explicit real-model probe of the production runtime; not a replacement benchmark task."""
import argparse
import asyncio
import hashlib
import json
from pathlib import Path
import re
import secrets
import subprocess
import tempfile
import uuid
from hw3 import DEFAULT_LOCAL_MODEL
from hw3.contracts import ROOT
from hw3.runtime_agent import AgentRuntime
from hw3.notes_client import TrustedSession
from hw3.note_store import NoteStore
from hw3.search_adventure import SearchAdventure
from hw3.trace import sanitize

QUESTION='Що відомо про дублікат квитанції Нелл Вей і де його знайти? Перекажи своїми словами без лапок із посиланням на джерело.'

async def run(args):
    question=args.question or QUESTION
    if args.provider=='openai':
        from hw3.openai_adapter import OpenAIAdapter,DollarBudget
        model=OpenAIAdapter(DollarBudget())
    else:
        from hw3.model import OllamaAdapter
        model=OllamaAdapter(args.model);model.inspect()
    with tempfile.TemporaryDirectory(prefix='hw3-real-memory-') as temporary:
        path=Path(temporary)/'synthetic.sqlite3'
        store=NoteStore(path)
        with SearchAdventure() as native:
            agent=AgentRuntime(model,native,TrustedSession('synthetic-memory-reviewer','A',path,secrets.token_bytes(32)),
                               store,session=uuid.uuid4().hex,as_of='2026-12-06')
            turns=[]
            before=await agent.answer(question);turns.append({'label':'before','request':question,'response':before})
            agent.feedback(before['response_id'],'one_sentence')
            after=await agent.answer(question);turns.append({'label':'after_feedback','request':question,'response':after})
            agent.reset()
            fresh=await agent.answer(question);turns.append({'label':'fresh','request':question,'response':fresh})
            agent.compact()
            pronoun='А де саме її знайти?'
            compacted=await agent.answer(pronoun);turns.append({'label':'after_compaction','request':pronoun,'response':compacted})
            def cites(response):
                return any(c['document_id']=='dm_redwater_nell_vey' and any(s.get('anchor')=='duplicate-receipt'
                    for s in c['locator'].get('sections',[])) for c in response['citations'])
            checks={'all_completed':all(t['response']['stop_reason']=='final' for t in turns),
                    'same_receipt_source_each_turn':all(cites(t['response']) for t in turns),
                    'one_sentence_after':len(re.findall(r'[.!?](?:\s|$)',after['answer']))<=1,
                    'shorter_after':len(after['answer'])<len(before['answer']),
                    'fresh_preference_clear':fresh['memory_before']['summary']['preferences']=={},
                    'compacted_recent_empty':compacted['memory_before']['recent_count']==0,
                    'zero_writes':not any(e.get('tool')=='save_session_note' for e in agent.events)}
            trace=sanitize({'responses':agent.responses,'events':agent.events})
            result={'mode':'actual_shared_runtime_separate_memory_probe','benchmark_task':False,
                    'model':model.identity,'command':subprocess.list2cmdline(__import__('sys').argv),
                    'revision':subprocess.check_output(['git','rev-parse','HEAD'],cwd=ROOT,text=True).strip(),
                    'runtime_sha256':hashlib.sha256((ROOT/'hw3/runtime_agent.py').read_bytes()).hexdigest(),
                    'turns':[dict(t,response=trace['responses'][i]) for i,t in enumerate(turns)],
                    'events':trace['events'],'checks':checks,'passed':all(checks.values()),
                    'usage':getattr(model,'calls',None)}
            args.output.parent.mkdir(parents=True,exist_ok=True)
            with args.output.open('x',encoding='utf-8') as out: json.dump(result,out,ensure_ascii=False,indent=2)
            print(json.dumps({'passed':result['passed'],'checks':checks,'output':str(args.output)}))
            return 0 if result['passed'] else 1

if __name__=='__main__':
    parser=argparse.ArgumentParser()
    parser.add_argument('--provider',required=True,choices=('ollama','openai'))
    parser.add_argument('--model',default=DEFAULT_LOCAL_MODEL)
    parser.add_argument('--output',type=Path,required=True)
    parser.add_argument('--question',help='Explicit user question; no routing or pre-run retrieval')
    args=parser.parse_args()
    if args.output.exists(): parser.error('Use a new output path')
    raise SystemExit(asyncio.run(run(args)))

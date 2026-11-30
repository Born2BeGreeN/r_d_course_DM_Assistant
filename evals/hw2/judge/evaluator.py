"""Versioned evaluation judge, separate from the answerer's internal verifier."""
from dataclasses import asdict
from pathlib import Path
import hashlib
import json
from typing import Literal
from pydantic import BaseModel,ConfigDict,Field
from src.ollama import OllamaConfig,OllamaProvider
from src.providers import Sampling,ProviderError
from hw2.retrieval import ROOT,encoded,digest
from evals.hw2.scorers import norm,structure,score

MODEL='qwen2.5:3b'
MODEL_DIGEST='357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b'
SETTINGS=dict(context_size=8192,max_output_tokens=1024,temperature=0,top_p=.9,timeout_s=180)
PROMPTS={name:ROOT/f'evals/hw2/judge/prompts/{name}_v1.txt' for name in ('atomic','faithfulness','correctness')}

class Strict(BaseModel): model_config=ConfigDict(extra='forbid',strict=True)
class Atom(Strict):
    parent_id:int=Field(ge=1)
    text:str=Field(min_length=1,max_length=1000)
class Atoms(Strict): atoms:list[Atom]=Field(min_length=1,max_length=32)
class Support(Strict):
    status:Literal['supported','contradicted','not_established']
    reason:str=Field(min_length=1,max_length=500)
class FactVerdict(Strict):
    fact_id:str
    status:Literal['met','contradicted','not_met']
    reason:str=Field(min_length=1,max_length=500)
class Correctness(Strict):
    status:Literal['correct','partial','incorrect','abstention_correct','abstention_wrong']
    facts:list[FactVerdict]
    reason:str=Field(min_length=1,max_length=500)


def atomize_checked(claims,parsed):
    cursor={i:0 for i in range(1,len(claims)+1)};covered={i:[] for i in cursor};last=1;units=[]
    drop={'and','or','but','та','і','й','або','але'}
    for n,a in enumerate(parsed.atoms,1):
        if a.parent_id not in cursor or a.parent_id<last: raise ValueError('Unknown/reordered atomic parent')
        source=claims[a.parent_id-1]['text'];start=source.find(a.text,cursor[a.parent_id])
        if start<0: raise ValueError('Atom is not an ordered verbatim source substring')
        cursor[a.parent_id]=start+len(a.text);last=a.parent_id;covered[a.parent_id].append(a.text)
        units.append(dict(atom_id=f'atom{n}',parent_id=a.parent_id,text=a.text,chunk_id=claims[a.parent_id-1]['chunk_id']))
    for i,c in enumerate(claims,1):
        original=[t for t in norm(c['text']).split() if t not in drop]
        actual=[t for t in norm(' '.join(covered[i])).split() if t not in drop]
        if actual!=original: raise ValueError('Atomizer omitted, duplicated or rewrote substantive content')
    return units


def request(provider,name,payload,schema,log):
    prompt=PROMPTS[name].read_text(encoding='utf-8-sig');user=encoded(payload).decode()
    bound=len(prompt.encode())+len(user.encode())+len(encoded(schema.model_json_schema()))+512
    if bound+SETTINGS['max_output_tokens']>SETTINGS['context_size']: raise ValueError('Judge input exceeds conservative context budget; no truncation allowed')
    trace=dict(phase=name,prompt_sha256=digest(PROMPTS[name]),input=payload,input_upper_bound=bound,settings=SETTINGS,schema=schema.model_json_schema())
    log.append(trace)
    try:
        r=provider.generate(text=user,prompt=prompt,schema=schema.model_json_schema(),sampling=Sampling(0,.9,1024),timeout_s=180)
    except ProviderError as exc:
        trace['response']=asdict(exc.response);raise
    trace['response']=asdict(r)
    if r.error or r.returned_model!=MODEL or r.finish_status!='stop': raise ValueError('Judge execution/model mismatch')
    if r.usage.input_tokens is None or r.usage.input_tokens>bound or r.usage.input_tokens+1024>8192: raise ValueError('Missing or excessive judge input telemetry')
    return schema.model_validate_json(r.raw_text)


def evaluate(result,reference,provider=None):
    report=dict(status='eval_error',judge_version='v1',model=MODEL,model_digest=MODEL_DIGEST,settings=SETTINGS,
        evaluator_code_sha256=digest(Path(__file__)),
        prompt_sha256={k:digest(v) for k,v in PROMPTS.items()},calls=[],
        faithfulness=dict(supported=0,assessed=0,rate=None),correctness=None)
    owned=provider is None
    try:
        structural=structure(result)
        if not structural['valid']: raise ValueError('Structural input invalid: '+','.join(structural['errors']))
        if score(result,reference)['execution_error']: raise ValueError('Answer execution error, not a valid refusal')
        if provider is None:
            provider=OllamaProvider(OllamaConfig(model=MODEL,context_size=8192,timeout_s=180,sampling=Sampling(0,.9,1024)))
        runtime=provider.runtime();report['runtime']=runtime
        if not runtime.get('ready') or runtime.get('model',{}).get('digest')!=MODEL_DIGEST: raise RuntimeError('Judge unavailable or model digest differs')
        claims=result['claims'];units=[];verdicts=[]
        if claims:
            parsed=request(provider,'atomic',dict(claims=[dict(parent_id=i,text=c['text']) for i,c in enumerate(claims,1)]),Atoms,report['calls'])
            units=atomize_checked(claims,parsed)
            packed={c['chunk_id']:c for c in result['packed_context']}
            for atom in units:
                parent=claims[atom['parent_id']-1];row=packed[atom['chunk_id']]
                evidence=dict(chunk_id=row['chunk_id'],document_id=row['document_id'],version=row['version'],
                    cited_span=parent['supporting_span'],packed_chunk_text=row['text'],sections=row['sections'],pages=row['pages'])
                # No expected answer, aliases or labels enter this faithfulness call.
                verdict=request(provider,'faithfulness',dict(question=result['question'],scope=result['filters'],claim=atom['text'],cited_evidence=evidence),Support,report['calls'])
                verdicts.append(dict(atom,**verdict.model_dump()))
        correctness=request(provider,'correctness',dict(question=result['question'],scope=result['filters'],answer=result['answer'],decision=result['decision'],expected_answerability=reference['expected_answerability'],reference_facts=reference['essential_facts']),Correctness,report['calls'])
        expected=[f['fact_id'] for f in reference['essential_facts']]
        if [f.fact_id for f in correctness.facts]!=expected: raise ValueError('Missing, duplicate or reordered correctness fact verdicts')
        met=sum(v.status=='met' for v in correctness.facts)
        if correctness.status=='correct' and (not claims or reference['expected_answerability']!='answerable' or met!=len(expected)): raise ValueError('Inconsistent correctness verdict')
        if correctness.status=='partial' and (not claims or not 0<met<len(expected)): raise ValueError('Inconsistent partial verdict')
        if correctness.status.startswith('abstention_'):
            needed='abstention_correct' if reference['expected_answerability']=='unanswerable' else 'abstention_wrong'
            if claims or correctness.status!=needed: raise ValueError('Inconsistent abstention verdict')
        supported=sum(v['status']=='supported' for v in verdicts)
        report.update(status='ok',faithfulness=dict(supported=supported,assessed=len(verdicts),rate=supported/len(verdicts) if verdicts else None,claims=verdicts),correctness=correctness.model_dump())
        report['overall_pass']=correctness.status=='abstention_correct' if not claims else correctness.status=='correct' and supported==len(verdicts) and len(verdicts)>0
    except Exception as exc:
        report['error']=f'{type(exc).__name__}: {exc}'
        report['overall_pass']=None
    finally:
        if owned and provider is not None: provider.close()
    return report

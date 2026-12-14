"""Model-selected atomic boundaries; source text is partitioned only in code."""
import re
from typing import Literal
from pydantic import create_model, Field
from hw2.contracts import request
from hw2.retrieval import ROOT, digest
from evals.hw2.scorers import structure
from evals.hw2.judge.evaluator import Strict, Support, MODEL, MODEL_DIGEST, PROMPTS
from src.ollama import OllamaProvider, OllamaConfig
from src.providers import Sampling

PROMPT=ROOT/'evals/hw2/judge/prompts/boundaries_v2.txt'


def tokens(text):
    return [dict(id=i,start=m.start(),word=m.group()) for i,m in enumerate(re.finditer(r'\S+',text))]


def partition(text, cuts):
    words=tokens(text)
    if any(type(c) is not int or c<=0 or c>=len(words) for c in cuts):
        raise ValueError('Invalid atomic boundary')
    offsets=[0]+[words[c]['start'] for c in sorted(set(cuts))]+[len(text)]
    return [dict(start=a,end=b,text=text[a:b]) for a,b in zip(offsets,offsets[1:])]


def evaluate(result, provider=None, *, active=False):
    report=dict(status='eval_error',version='boundaries_v2_faithfulness_v1',calls=[],
                supported=0,assessed=0,rate=None,prompt_sha256=digest(PROMPT))
    owned=provider is None
    try:
        if not structure(result)['valid']: raise ValueError('Invalid structural citations or supplied context')
        if not result['claims']:
            report['status']='ok'; return report
        from hw2 import model_profile
        if active:
            report.update(model=model_profile.MODEL, model_digest=model_profile.MODEL_DIGEST, think=False)
        if provider is None:
            provider=(model_profile.provider(768) if active else
                      OllamaProvider(OllamaConfig(model=MODEL,context_size=8192,timeout_s=180,sampling=Sampling(0,.9,768))))
        runtime=provider.runtime();report['runtime']=runtime
        if active:
            model_profile.check_runtime(runtime)
        elif not runtime.get('ready') or runtime.get('model',{}).get('digest')!=MODEL_DIGEST:
            raise RuntimeError('Faithfulness judge missing/digest mismatch')
        by_id={r['chunk_id']:r for r in result['packed_context']}; verdicts=[]
        for parent_id,parent in enumerate(result['claims'],1):
            words=tokens(parent['text']); cuts=[]
            if len(words)>1:
                Boundaries=create_model('Boundaries',__base__=Strict,
                    split_before=(list[Literal[tuple(range(1,len(words)))]],Field(max_length=31)))
                parsed=request(provider,PROMPT.read_text(encoding='utf-8-sig'),
                    dict(claim=parent['text'],words=[dict(id=w['id'],word=w['word']) for w in words]),
                    Boundaries,report['calls'],'boundaries')
                cuts=parsed.split_before
            for unit in partition(parent['text'],cuts):
                row=by_id[parent['chunk_id']]
                # No reference answer or human labels enter this call.
                evidence=dict(chunk_id=row['chunk_id'],document_id=row['document_id'],version=row['version'],
                              packed_chunk_text=row['text'])
                verdict=request(provider,PROMPTS['faithfulness'].read_text(encoding='utf-8-sig'),
                    dict(question=result['question'],scope=result['filters'],claim=unit['text'],
                         parent_claim=parent['text'],cited_evidence=evidence),Support,report['calls'],'faithfulness')
                verdicts.append(dict(unit,atom_id=f'atom{len(verdicts)+1}',parent_id=parent_id,
                                     chunk_id=row['chunk_id'],**verdict.model_dump()))
        supported=sum(v['status']=='supported' for v in verdicts)
        report.update(status='ok',claims=verdicts,supported=supported,assessed=len(verdicts),rate=supported/len(verdicts))
    except Exception as exc: report['error']=f'{type(exc).__name__}: {exc}'
    finally:
        if owned and provider is not None: provider.close()
    return report

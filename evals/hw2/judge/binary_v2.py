"""Overall binary judge v2; labels are joined only AFTER inference."""
from dataclasses import asdict
from pathlib import Path
from typing import Literal
from pydantic import BaseModel,ConfigDict,Field
from src.ollama import OllamaProvider,OllamaConfig
from src.providers import Sampling,ProviderError
from hw2.retrieval import ROOT,digest,encoded
from evals.hw2.judge.evaluator import MODEL,MODEL_DIGEST

PROMPT=ROOT/'evals/hw2/judge/prompts/binary_v2.txt'
SETTINGS=dict(context_size=8192,max_output_tokens=512,temperature=0,top_p=.9,timeout_s=180)
class Verdict(BaseModel):
    model_config=ConfigDict(extra='forbid',strict=True)
    verdict:Literal['pass','fail']
    reason:str=Field(min_length=1,max_length=1000)


def payload(result,reference):
    # Explicit field projection excludes human labels, notes and internal verifier judgments.
    return dict(question=result['question'],scope=result['filters'],answer=result['answer'],
        claims=[{k:c[k] for k in ('text','chunk_id','supporting_span')} for c in result.get('claims',[])],
        supplied_evidence=[{k:c[k] for k in ('chunk_id','document_id','title','version','text','sections','pages')} for c in result['packed_context']],
        expected_answerability=reference['expected_answerability'],
        reference_facts=[dict(fact_id=f['fact_id'],expected=f['expected'],accepted_aliases=f.get('accepted_aliases',[])) for f in reference['essential_facts']])


def evaluate(result,reference,provider=None):
    report=dict(status='eval_error',judge_version='binary_v2',model=MODEL,model_digest=MODEL_DIGEST,settings=SETTINGS,
                prompt_sha256=digest(PROMPT),code_sha256=digest(Path(__file__)),verdict=None,calls=[])
    owned=provider is None
    try:
        data=payload(result,reference);prompt=PROMPT.read_text(encoding='utf-8-sig');text=encoded(data).decode()
        bound=len(prompt.encode())+len(text.encode())+len(encoded(Verdict.model_json_schema()))+512
        if bound+512>8192: raise ValueError('Conservative judge context budget exceeded')
        if provider is None: provider=OllamaProvider(OllamaConfig(model=MODEL,context_size=8192,timeout_s=180,sampling=Sampling(0,.9,512)))
        runtime=provider.runtime();report['runtime']=runtime
        if not runtime.get('ready') or runtime.get('model',{}).get('digest')!=MODEL_DIGEST: raise RuntimeError('Local judge missing or digest changed')
        trace=dict(input=data,prompt_sha256=digest(PROMPT),input_upper_bound=bound,schema=Verdict.model_json_schema());report['calls'].append(trace)
        try:
            response=provider.generate(text=text,prompt=prompt,schema=Verdict.model_json_schema(),sampling=Sampling(0,.9,512),timeout_s=180)
        except ProviderError as exc:
            trace['response']=asdict(exc.response);raise
        trace['response']=asdict(response)
        if response.error or response.returned_model!=MODEL or response.finish_status!='stop': raise ValueError('Judge execution failed')
        if response.usage.input_tokens is None or response.usage.input_tokens>bound: raise ValueError('Judge token telemetry missing or over bound')
        parsed=Verdict.model_validate_json(response.raw_text)
        report.update(status='ok',**parsed.model_dump())
    except Exception as exc: report['error']=f'{type(exc).__name__}: {exc}'
    finally:
        if owned and provider is not None: provider.close()
    return report

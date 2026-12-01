"""Same overall rubric as v2, without repeated answer/evidence text."""
from pathlib import Path
from hw2.contracts import request
from hw2.retrieval import digest
from evals.hw2.judge.binary_v2 import MODEL, MODEL_DIGEST, SETTINGS, Verdict, PROMPT
from src.ollama import OllamaProvider, OllamaConfig
from src.providers import Sampling


def payload(result, reference):
    return dict(question=result['question'], scope=result['filters'], answer=result['answer'],
        supplied_evidence=[dict(chunk_id=c['chunk_id'], document_id=c['document_id'],
                               version=c['version'], text=c['text']) for c in result['packed_context']],
        expected_answerability=reference['expected_answerability'],
        reference_facts=[dict(expected=f['expected'], accepted_aliases=f.get('accepted_aliases', []))
                         for f in reference['essential_facts']])


def evaluate(result, reference, provider=None):
    report=dict(status='eval_error', judge_version='binary_v3', rubric_version='binary_v2',
        model=MODEL, model_digest=MODEL_DIGEST, settings=SETTINGS, prompt_sha256=digest(PROMPT),
        code_sha256=digest(Path(__file__)), verdict=None, calls=[])
    owned=provider is None
    try:
        if provider is None:
            provider=OllamaProvider(OllamaConfig(model=MODEL, context_size=8192, timeout_s=180, sampling=Sampling(0,.9,512)))
        runtime=provider.runtime(); report['runtime']=runtime
        if not runtime.get('ready') or runtime.get('model',{}).get('digest')!=MODEL_DIGEST:
            raise RuntimeError('Local judge missing or digest changed')
        parsed=request(provider, PROMPT.read_text(encoding='utf-8-sig'), payload(result,reference),
                       Verdict, report['calls'], 'binary', output=512)
        report.update(status='ok', **parsed.model_dump())
    except Exception as exc: report['error']=f'{type(exc).__name__}: {exc}'
    finally:
        if owned and provider is not None: provider.close()
    return report

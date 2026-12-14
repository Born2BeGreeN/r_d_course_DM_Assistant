"""Existing binary rubric evaluated by the frozen Qwen3 Instruct judge."""
from evals.hw2.judge.binary_v3 import PROMPT, SETTINGS, Verdict, payload
from hw2.contracts import request
from hw2.model_profile import MODEL, MODEL_DIGEST, OLLAMA_VERSION, check_runtime, provider as active_provider
from hw2.retrieval import digest


def evaluate(result, reference, provider=None):
    report = dict(status='eval_error', judge_version='binary_v4', rubric_version='binary_v2',
                  model=MODEL, model_digest=MODEL_DIGEST, ollama_version=OLLAMA_VERSION,
                  settings={**SETTINGS, 'think': False}, prompt_sha256=digest(PROMPT),
                  verdict=None, calls=[])
    owned = provider is None
    try:
        if owned:
            provider = active_provider(512)
        report['runtime'] = provider.runtime()
        check_runtime(report['runtime'])
        decision = request(provider, PROMPT.read_text(encoding='utf-8-sig'), payload(result, reference),
                           Verdict, report['calls'], 'binary', output=512)
        report.update(status='ok', **decision.model_dump())
    except Exception as exc:
        report['error'] = f'{type(exc).__name__}: {exc}'
    finally:
        if owned and provider is not None:
            provider.close()
    return report

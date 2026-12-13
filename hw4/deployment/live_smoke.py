"""One real, synthetic public question via the packaged API. Export only matching safe metadata."""
import argparse
from datetime import datetime, timedelta, timezone
import json
import re
import subprocess
import sys


def client_request():
    import httpx
    from hw4.api import Settings
    from hw4.http_contracts import AskResponse, Grant

    settings = Settings.from_env()
    public = next((key for key, actor in settings.api_keys.items() if isinstance(actor, Grant)
                   and not actor.campaigns and not actor.can_observe), None)
    if public is None:
        raise ValueError('public_demo_grant_required')
    with httpx.Client(base_url='http://127.0.0.1:8000', timeout=240, trust_env=False) as client:
        client.get('/healthz').raise_for_status()
        reply = client.post('/v1/ask', headers={'X-API-Key': public},
                            json={'mode': 'public_lookup', 'question': 'In the adventure sources, where does Nell work?'})
        reply.raise_for_status()
        wire = AskResponse.model_validate(reply.json())
        if reply.headers.get('x-trace-id') != wire.trace_id:
            raise ValueError('unmatched_response_trace')
    return {'trace_id': wire.trace_id, 'http_status': reply.status_code, 'status': wire.status,
            'sources': len(wire.sources), 'ollama_url': settings.base_url, 'model': settings.options.model}


def from_host():
    # The endpoint, secrets and input stay inside the Compose service. Correlate by
    # server trace ID so unrelated traffic or an answer-cache hit cannot pass this probe.
    since = (datetime.now(timezone.utc) - timedelta(seconds=5)).isoformat()
    compose = ['docker', 'compose']
    probe = subprocess.run([*compose, 'exec', '-T', 'api', '/app/hw4/.venv/bin/python',
                            '-m', 'hw4.deployment.live_smoke', '--inside'], capture_output=True, timeout=270)
    if probe.returncode:
        raise RuntimeError('in_container_API_request_failed')
    result = json.loads(probe.stdout)
    trace = result['trace_id']
    if not re.fullmatch('[a-f0-9]{32}', trace):
        raise ValueError('invalid_trace_id')
    logs = subprocess.run([*compose, 'logs', '--no-color', '--no-log-prefix', '--since', since, 'api'],
                          capture_output=True, check=True, timeout=20)
    matched = []
    for line in logs.stdout.splitlines():
        if trace.encode() not in line or not line.startswith(b'{'):
            continue
        span = json.loads(line)
        if (span.get('trace_id') == trace and span.get('route') == 'ask'
                and span.get('stage') == 'model' and span.get('provider') == 'ollama'
                and span.get('provider_status') == 200 and span.get('outcome') == 'ok'):
            matched.append({k: span.get(k) for k in ('provider_status', 'input_tokens', 'output_tokens')})
    if not matched:
        raise RuntimeError('no_successful_Ollama_model_span_for_this_request')
    return {**result, 'ollama_calls_with_http_200': matched}


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--inside', action='store_true', help=argparse.SUPPRESS)
    try:
        result = client_request() if parser.parse_args().inside else from_host()
    except Exception as error:
        # Validation errors could contain model output. Keep failure output metadata-only.
        print('Local model smoke failed (' + type(error).__name__ + ').', file=sys.stderr)
        sys.exit(1)
    print(json.dumps(result, ensure_ascii=True))

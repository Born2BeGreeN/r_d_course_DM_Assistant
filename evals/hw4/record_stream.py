"""Record one public SSE question on a local Compose service. Requires the locked HW4 environment."""
import argparse
import asyncio
from datetime import datetime, timedelta, timezone
import json
import os
from pathlib import Path
import re
import subprocess
import sys
import time

import httpx

from hw4.benchmark_client import _sse_events
from hw4.benchmark_report import safe_spans
from hw4.http_contracts import AskResponse
from hw4.privacy import redact_nested
from hw4.v1 import PROGRESS_STAGES


QUESTION = 'In the adventure sources, where does Nell work?'


async def receive(port, key):
    async with httpx.AsyncClient(base_url=f'http://127.0.0.1:{port}', trust_env=False, timeout=180) as client:
        timeline = []
        result = None
        started = time.perf_counter()
        elapsed = lambda: round((time.perf_counter() - started) * 1000, 3)
        async with asyncio.timeout(240), client.stream(
            'POST', '/v1/ask/stream', headers={'X-API-Key': key},
            json={'mode': 'public_lookup', 'question': QUESTION},
        ) as response:
            response.raise_for_status()
            trace = response.headers['x-trace-id']
            if not re.fullmatch('[a-f0-9]{32}', trace) or not response.headers['content-type'].startswith('text/event-stream'):
                raise ValueError('invalid_stream')
            async for event, raw in _sse_events(response):
                arrived = elapsed()
                data = json.loads(raw)
                if result is not None or data.get('trace_id') != trace:
                    raise ValueError('invalid_trace_or_terminal')
                if event == 'progress' and data.get('stage') in PROGRESS_STAGES | {'accepted'}:
                    timeline.append({'event': 'progress', 'stage': data['stage'], 'client_ms': arrived})
                elif event == 'result':
                    result = AskResponse.model_validate(data)
                    if result.status != 'answer' or not result.sources or not result.answer.strip():
                        raise ValueError('cited_answer_required')
                    if redact_nested(data, (key,)) != data:
                        raise ValueError('unsafe_recording')
                    timeline.append({'event': 'result', 'client_ms': arrived})
                else:
                    raise ValueError('could_not_record_validated_result')
            end_ms = elapsed()
    if not result or timeline[0].get('stage') != 'accepted':
        raise ValueError('missing_result_or_progress')
    return result, timeline, end_ms


def command(args, directory):
    return subprocess.run(args, cwd=directory, capture_output=True, check=True, timeout=30).stdout


def record(args):
    start = datetime.now(timezone.utc)
    result, timeline, end_ms = asyncio.run(receive(args.port, os.environ['HW4_PUBLIC_API_KEY']))
    since = (start - timedelta(seconds=2)).isoformat()
    lines = command(['docker', 'compose', 'logs', '--since', since, '--no-color', '--no-log-prefix', 'api'],
                    args.compose_dir).splitlines()
    trace = result.trace_id
    spans, _ = safe_spans(json.loads(line) for line in lines if line.startswith(b'{') and trace.encode() in line)
    stages = spans[trace]
    successful = [s for s in stages if s['stage'] == 'model' and s['provider'] == 'ollama' and s['provider_status'] == 200]
    if not successful or not any(s['stage'] == 'output_guardrail' and s['outcome'] == 'validated' for s in stages):
        raise ValueError('missing_model_or_evidence_validation')
    container = command(['docker', 'compose', 'ps', '-q', 'api'], args.compose_dir).decode().strip()
    image = command(['docker', 'inspect', '--format', '{{.Image}}', container], args.compose_dir).decode().strip()
    model = command(['docker','compose','exec','-T','api','printenv','HW4_OLLAMA_MODEL'], args.compose_dir).decode().strip()
    if not re.fullmatch(r'[A-Za-z0-9][A-Za-z0-9_:./-]{0,120}', model):
        raise ValueError('invalid_model_label')
    return {
        'kind': 'RECORDING_REAL_LOCAL_SSE', 'recorded_utc': start.isoformat(),
        'compose_checkout_sha': command(['git','rev-parse','HEAD'], args.compose_dir).decode().strip(),
        'running_image_id': image, 'model': model, 'trace_id': trace, 'public_question': QUESTION,
        'public_result': result.model_dump(include={'status','answer','sources'}),
        'client_timeline': timeline, 'client_e2e_ms': end_ms,
        'client_first_visible_answer_ms': timeline[-1]['client_ms'],
        'server_spans': [{k: v for k, v in s.items() if k != 'span_id'} for s in stages],
    }


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--port', type=int, default=8000)
    parser.add_argument('--compose-dir', type=Path, default=Path.cwd())
    parser.add_argument('--output', type=Path, help='Create a new recording, refusing to overwrite')
    args = parser.parse_args()
    try:
        value = record(args)
        if args.output:
            with args.output.open('x', encoding='utf-8', newline='\n') as target:
                print(json.dumps(value, ensure_ascii=False, indent=2, allow_nan=False), file=target)
        print(json.dumps({k: value[k] for k in ('kind','trace_id','client_first_visible_answer_ms','client_e2e_ms')}))
    except Exception as exc:
        sys.exit('Recording failed (' + type(exc).__name__ + '). Verify the local stack, port and public grant.')

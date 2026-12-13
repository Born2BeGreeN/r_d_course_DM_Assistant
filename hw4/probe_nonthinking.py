"""Explicit live local diagnostic on a fixed synthetic greeting; never a full baseline."""
import argparse
import asyncio
from datetime import datetime, timezone
import json
from pathlib import Path
import secrets
import tempfile
import time

import httpx

from hw3.note_store import NoteStore
from hw3.notes_client import TrustedSession
from hw3.response_contract import FinalError, parse_final
from hw4.baseline import ROOT, sha
from hw4.provider import AsyncOllama, OllamaModel, OllamaOptions
from hw4.service import BlockingPool, HttpRuntime, SearchOwner

QUESTION = 'Привіт! Чим ти можеш допомогти?'


async def probe(args):
    directory = args.output.resolve()
    directory.mkdir(parents=True, exist_ok=False)
    report = {'created_utc': datetime.now(timezone.utc).isoformat(),
              'kind': 'new_live_local_nonthinking_diagnostic', 'full_suite': False,
              'question': QUESTION, 'profile': {'model': args.model, 'context': 4096,
                                               'think': False, 'temperature': 0},
              'external_api_charge_usd': 0, 'hardware_cost_usd': None,
              'calls': [], 'repeats': [], 'source_sha256': {
                  p: sha(ROOT/p) for p in ('hw4/probe_nonthinking.py', 'hw4/provider.py',
                      'hw4/service.py', 'hw3/runtime_agent.py', 'hw3/response_contract.py',
                      args.profile.as_posix())}}
    blocking, search = BlockingPool(workers=2, capacity=8), SearchOwner()
    options = OllamaOptions(model=args.model, context=4096, think=False)
    (ROOT/'hw4/runtime').mkdir(exist_ok=True)
    try:
        async with httpx.AsyncClient(base_url='http://127.0.0.1:11434', trust_env=False) as client:
            provider = AsyncOllama(client)
            identity = await provider.inspect(options)
            report['identity'] = identity
            show = await provider.request('POST', '/api/show', {'model': args.model}, 10)
            report['model_metadata'] = {
                'template_source': show.get('template_source'),
                'thinking': show.get('thinking'),
                'capabilities': show.get('capabilities'),
                'general': {k: v for k, v in show.get('model_info', {}).items()
                            if k.startswith('general.')},
            }
            model = OllamaModel(provider, options, identity)
            await search.start()
            for repeat in range(1, args.repeats+1):
                records = []
                attempts = 0

                class Capture:
                    def __init__(self):
                        self.identity = identity

                    async def achat(self, call):
                        nonlocal attempts
                        attempts += 1
                        start = time.monotonic()
                        raw = await model.achat(call)
                        message = raw.get('message', {})
                        text = message.get('content', '')
                        name = f'repeat-{repeat}-call-{len(records)+1}.txt'
                        with (directory/name).open('x', encoding='utf-8', newline='') as stream:
                            stream.write(text)
                        try:
                            json.loads(text)
                        except (ValueError, TypeError):
                            valid_json = False
                        else:
                            valid_json = True
                        record = {'repeat': repeat, 'call': len(records)+1,
                                  'duration_s': round(time.monotonic()-start, 3),
                                  'schema_requested': call.response_schema is not None,
                                  'done_reason': raw.get('done_reason'),
                                  'input_tokens': raw.get('prompt_eval_count'),
                                  'output_tokens': raw.get('eval_count'),
                                  'nonempty_thinking_field': bool(message.get('thinking')),
                                  'thinking_markers_in_content': '<think>' in text or '</think>' in text,
                                  'tool_call_count': len(message.get('tool_calls') or []),
                                  'raw_content_is_json': valid_json,
                                  'content_file': name, 'content_sha256': sha(directory/name)}
                        # Apply the original validator directly to the unmodified greeting.
                        try:
                            parse_final(text, {}, {}, [])
                        except FinalError as error:
                            record['greeting_contract'] = str(error)
                        else:
                            record['greeting_contract'] = 'PASS'
                        records.append(record)
                        report['calls'].append(record)
                        print(json.dumps(record), flush=True)
                        return raw

                with tempfile.TemporaryDirectory(prefix='nonthinking-', dir=ROOT/'hw4/runtime') as temp:
                    trusted = TrustedSession('synthetic-nonthinking-probe', 'A',
                                             Path(temp)/'notes.sqlite3', secrets.token_bytes(32))
                    store = await blocking.run(NoteStore, trusted.database, finish_on_cancel=True)
                    runtime = HttpRuntime(Capture(), None, trusted, store, session=f'probe-{repeat}',
                                          approval=lambda *_: False, search_owner=search, blocking=blocking)
                    print(f'START repeat {repeat}', flush=True)
                    start = time.monotonic()
                    response = await runtime.answer(QUESTION)
                    outcome = {'repeat': repeat, 'duration_s': round(time.monotonic()-start, 3),
                               'status': response['status'], 'stop_reason': response['stop_reason'],
                               'response_id': response['response_id'], 'model_calls': len(records),
                               'attempted_model_calls': attempts,
                               'runtime_limits': runtime.limits,
                               'provider_events': [event for event in runtime.events
                                                   if event['event'].startswith('provider_')],
                               'validation_events': [{k: v for k, v in event.items() if k in
                                   ('event', 'code', 'turn')} for event in runtime.events
                                   if event['event'] == 'final_validation']}
                    outcome['diagnostic_status'] = 'PASS' if (
                        response['stop_reason'] == 'final' and response['status'] == 'answer'
                        and len(records) == 1 and records[0]['greeting_contract'] == 'PASS'
                        and records[0]['done_reason'] == 'stop' and records[0]['tool_call_count'] == 0
                        and not records[0]['nonempty_thinking_field']
                        and not records[0]['thinking_markers_in_content']) else 'FAIL'
                    report['repeats'].append(outcome)
                    await blocking.run(runtime.reset, finish_on_cancel=True)
                    print(json.dumps(outcome), flush=True)
        report['client_closed'] = client.is_closed
    except Exception as error:
        report['error_type'] = type(error).__name__
        raise
    finally:
        try:
            await search.close()
        finally:
            await blocking.close()
            report['diagnostic_status'] = 'PASS' if (
                len(report['repeats']) == args.repeats and
                all(r['diagnostic_status'] == 'PASS' for r in report['repeats'])) else 'FAIL'
            with (directory/'report.json').open('x', encoding='utf-8') as stream:
                json.dump(report, stream, ensure_ascii=False, indent=2)
    print('Evidence:', directory/'report.json', flush=True)
    return 0 if report['diagnostic_status'] == 'PASS' else 1


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--live', action='store_true', required=True,
                        help='Explicitly authorize local model inference for this diagnostic.')
    parser.add_argument('--model', default='qwen3-hw4-instruct:4b')
    parser.add_argument('--profile', type=Path,
                        default=Path('prompts/hw4/ollama/qwen3_instruct_nothink_v1.Modelfile'))
    parser.add_argument('--repeats', type=int, choices=(1, 2), default=2)
    parser.add_argument('--output', type=Path, required=True, help='New evidence directory; never overwritten.')
    return asyncio.run(probe(parser.parse_args()))


if __name__ == '__main__':
    raise SystemExit(main())

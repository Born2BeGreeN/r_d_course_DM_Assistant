"""Explicit local-only synthetic demonstration; no paid provider or private data."""
import argparse
import json
from pathlib import Path
import time
import uuid

from hw3 import DEFAULT_LOCAL_MODEL
from hw3.contracts import ROOT, failure
from hw3.model import OllamaAdapter
from hw3.overlay_agent import OverlayAgent
from hw3.overlay_rag import OverlayIndex, OverlaySearch
from hw3.session_agent import SessionAgent
from hw3.session_memory import MemoryScope, SessionMemory, units


class SyntheticOnly:
    synthetic_only = True
    def search_adventure(self, arguments):
        return failure('RETRIEVAL_ERROR', 'Published retrieval intentionally disabled in this synthetic-only demonstration.')


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--model', default=DEFAULT_LOCAL_MODEL)
    parser.add_argument('--output', type=Path)
    parser.add_argument('--output-tokens', type=int, default=3072)
    parser.add_argument('--prompt-version', choices=['v2','v3'], default='v2')
    parser.add_argument('--question', default='When does the Redwater lost-property chest open, and where is the sample claim ticket?')
    parser.add_argument('--thinking', choices=['default','off','on'], default='default')
    args = parser.parse_args()
    path = args.output or ROOT/f'docs/hw3/evidence/memory_live_{uuid.uuid4().hex[:12]}.json'
    if path.exists(): parser.error('Choose a new evidence path.')
    model = OllamaAdapter(args.model, think={'default':None, 'off':False, 'on':True}[args.thinking])
    identity = model.inspect()
    scope = MemoryScope('synthetic-demo-user', uuid.uuid4().hex, 'A')
    memory = SessionMemory(scope, recent_tokens=512, summary_tokens=768)
    memory.set_adventure(scope, 'Synthetic Redwater')
    def agent(scope, memory):
        return SessionAgent(OverlayAgent(model, OverlaySearch(SyntheticOnly(), 'A'), deadline=240,
                                          token_ceiling=100000, output_tokens=args.output_tokens,
                                          memory_prompt=args.prompt_version, synthetic_only=True), memory, scope)
    active = agent(scope, memory)
    question = args.question
    report = {'kind': 'real_local_agent_synthetic_memory_demo', 'model': identity,
              'overlay_sha256': OverlayIndex().fingerprint, 'published_retrieval': 'disabled explicitly; synthetic-only',
              'style_application': 'trusted host renderer, not a claim of model training',
              'prompt_version': args.prompt_version, 'thinking':args.thinking,
              'synthetic_tool_schema': 'query-only first; observed rule_id allowed on follow-up; host fixes empty HW2 filters',
              'feedback_origin': 'explicit synthetic harness action',
              'question': question, 'as_of': '2026-12-06', 'transcript': [], 'passed': False}
    started = time.monotonic()
    def save():
        report['elapsed_s'] = round(time.monotonic()-started, 3)
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(report, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
    before = active.run(question, as_of=report['as_of'])
    report['transcript'].append({'step': 'before', 'response': before}); save()
    print(json.dumps({'step': 'before', 'status': before['status'], 'stop_reason': before['stop_reason']}), flush=True)
    if before['status'] != 'answer':
        print(json.dumps({'passed': False, 'evidence': str(path)})); return 1
    feedback = active.feedback(before['response_id'], 'one_sentence')
    report['transcript'].append({'step': 'explicit_feedback', 'request': 'Use one sentence for comparable answers for the rest of this session.', 'action': feedback}); save()
    after = active.run(question, as_of=report['as_of'])
    report['transcript'].append({'step': 'after', 'response': after}); save()
    print(json.dumps({'step': 'after', 'status': after['status'], 'style': after['style']}), flush=True)
    fresh_scope = MemoryScope(scope.principal, uuid.uuid4().hex, 'A')
    fresh = agent(fresh_scope, SessionMemory(fresh_scope))
    control = fresh.run(question, as_of=report['as_of'])
    report['transcript'].append({'step': 'fresh_session_control', 'response': control})
    source_ids = lambda r: sorted({c['evidence_id'] for c in r['citations']})
    report['same_sources'] = source_ids(before) == source_ids(after) == source_ids(control)
    report['memory_units'] = {'recent': units(memory.recent), 'summary': units(memory.summary),
                               'estimate': 'conservative UTF-8 byte token estimate'}
    report['passed'] = (after['status'] == control['status'] == 'answer' and report['same_sources']
                        and after['style'] == 'one_sentence' and control['style'] == 'default'
                        and after['answer'].count('.') == 1 and '\n' not in after['answer'])
    save()
    print(json.dumps({'passed': report['passed'], 'evidence': str(path)}))
    return 0 if report['passed'] else 1


if __name__ == '__main__':
    raise SystemExit(main())

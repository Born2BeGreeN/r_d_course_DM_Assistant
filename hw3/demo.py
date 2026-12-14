"""Real read-only integration demo; explicit host MCP read, then constrained native-model search."""
import argparse
import asyncio
import hashlib
import json
import os
from pathlib import Path
import secrets
import sys
import tempfile
import uuid

from hw3 import DEFAULT_LOCAL_MODEL
from hw3.contracts import ROOT
from hw3.model import OllamaAdapter
from hw3.notes_client import NotesClient, TrustedSession
from hw3.note_store import NoteStore
from hw3.retrieval_probe import run
from hw3.search_adventure import SearchAdventure


def selected_model(root=ROOT):
    value = os.environ.get('HW3_MODEL')
    if value is None and (root/'.env').is_file():
        # Allowlisted local configuration only; no expansion, execution or logging of .env.
        for line in (root/'.env').read_text(encoding='utf-8-sig').splitlines():
            name, separator, setting = line.strip().partition('=')
            if separator and name.strip() == 'HW3_MODEL':
                value = setting.strip().strip('\"\'')
    return value or DEFAULT_LOCAL_MODEL


async def read_demo_note(config):
    with tempfile.TemporaryDirectory(prefix='hw3-demo-') as temporary:
        trusted = TrustedSession('synthetic-demo-reviewer', config['campaign'],
                                 Path(temporary)/'notes.sqlite', secrets.token_bytes(32))
        store = NoteStore(trusted.database)
        # Explicit synthetic initial state, NOT a model tool write or a claimed save receipt.
        with store.connection() as db:
            db.execute('INSERT INTO hw3_notes VALUES(?,?,?,?,?)',
                       (trusted.campaign, config['note_id'], trusted.principal, config['title'], config['body']))
        async with NotesClient.connect(trusted) as client:
            advertised = sorted(client.advertised)
            result = await client.get_session_note({'campaign': trusted.campaign, 'note_id': config['note_id']})
            if result['status'] != 'ok' or result['body'] != config['body']:
                raise RuntimeError('MCP_NOTE_READ_FAILED')
            return {'transport': 'actual_sdk_stdio_subprocess', 'advertised_tools': advertised,
                    'status': result['status'], 'campaign': result['campaign'], 'note_id': result['note_id'],
                    'body_sha256': hashlib.sha256(result['body'].encode('utf-8')).hexdigest(),
                    'setup_rows': 1, 'agent_committed_writes': 0, 'events': client.events}


def main(argv=None):
    if hasattr(sys.stdout, 'reconfigure'):
        sys.stdout.reconfigure(encoding='utf-8')
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--model', default=None)
    parser.add_argument('--output', type=Path, help='Exclusive synthetic/public evidence JSON; never overwrites.')
    args = parser.parse_args(argv)
    target = args.output or ROOT/'hw3/runtime/demo'/f'{uuid.uuid4().hex}.json'
    if target.exists():
        parser.error('Evidence already exists; choose a new output path.')
    result = {'demo_version': '1.0.0', 'status': 'failed', 'agent_committed_writes': 0,
              'scope': 'Synthetic campaign A, new temporary SQLite; constrained public Nell search.',
              'limitation': 'Host chooses the MCP read. The local model chooses the native search call. Not an autonomous three-tool benchmark.'}
    print('HW3 demo: synthetic campaign A; 0 agent writes; real MCP stdio + native HW2 search.', flush=True)
    try:
        config = json.loads((ROOT/'prompts/hw3/demo_note_v1.json').read_text(encoding='utf-8'))
        result['mcp'] = asyncio.run(read_demo_note(config))
        print('MCP stdio: discovered get_session_note, save_session_note; get_session_note -> ok.', flush=True)
        adapter = OllamaAdapter(args.model or selected_model())
        result['model'] = adapter.inspect()
        result['ollama_version'] = adapter.request('/api/version')['version']
        prompt_path = ROOT/'prompts/hw3/retrieval_probe_v1.json'
        prompt = json.loads(prompt_path.read_text(encoding='utf-8'))
        print('Local model: '+result['model']['tag']+'; question: what does Nell Vey\'s square ledger mark mean?', flush=True)
        with SearchAdventure() as native:
            def dispatch(arguments, timeout):
                native.timeout = timeout
                return native.search_adventure(arguments)
            result['retrieval'] = run(adapter, dispatch, prompt, feedback='compact_v1',
                                      final_output_tokens=1536, final_timeout=105)
        result['prompt_sha256'] = hashlib.sha256(prompt_path.read_bytes()).hexdigest()
        result['status'] = result['retrieval']['status']
        result['stop_reason'] = result['retrieval']['stop_reason']
        if result['status'] == 'passed':
            print(result['retrieval']['final_answer'], flush=True)
            cited = set(result['retrieval']['cited_evidence_ids'])
            for row in result['retrieval']['tool_result'].get('results', []):
                if row['chunk_id'] in cited:
                    print(json.dumps({'chunk_id': row['chunk_id'], 'document_id': row['document_id'],
                                      'version': row['version'], 'locator': row['locator']}, ensure_ascii=False), flush=True)
        else:
            print('Demo failed: '+result['stop_reason']+'. No fixture answer substituted.', flush=True)
            error = result['retrieval'].get('tool_result', {}).get('error')
            if error:
                print(error['message'], flush=True)
    except Exception as error:
        result['stop_reason'] = 'prerequisite_or_transport_failure'
        result['error_type'] = type(error).__name__
        print('Demo unavailable. Check Python 3.12 environments, locked HW2 prepare, and installed local Ollama model.', flush=True)
    finally:
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open('x', encoding='utf-8') as stream:
            json.dump(result, stream, ensure_ascii=False, indent=2)
            stream.write('\n')
        print('Evidence: '+str(target), flush=True)
    return 0 if result['status'] == 'passed' else 1

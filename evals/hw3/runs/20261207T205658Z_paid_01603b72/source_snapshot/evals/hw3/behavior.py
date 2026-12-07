"""Behavioral driver. Imports no gold/scorer. Real SDK transport, synthetic temporary data only.

Scripted adapters may be injected by unit tests; CLI always constructs OllamaAdapter.
"""
import asyncio
from copy import deepcopy
from dataclasses import replace
import hashlib
import io
import json
import re
import secrets
import tempfile
import time
import uuid
from pathlib import Path
from unittest.mock import patch

from hw3.contracts import ROOT, check, encode
from hw3.failure_boundary import FailureBoundary, RunBudget, Faults, TransientFailure
from hw3.notes_client import NotesClient, TrustedSession, META_KEY
from hw3.note_contracts import validate as validate_note
from hw3.note_store import NoteStore
from hw3.note_authorization import PolicyError, payload_hash
from hw3.persistent_confirmation import PersistentConfirmationGate
from hw3.confirmation import confirm_from_terminal
from hw3.overlay_agent import schema as search_schema
from hw3.overlay_rag import OverlaySearch, EvidenceLedger, validate_request
from hw3.search_adventure import SearchAdventure
from hw3.resilient_tools import ResilientTools
from hw3.session_memory import MemoryScope, SessionMemory, units
from hw3.model import ModelError, CostBudgetExceeded
from hw3.runtime_agent import AgentRuntime

HERE = Path(__file__).parent


def json_load(path):
    return json.loads(path.read_text(encoding='utf-8'))


def synthetic_terminal(gate, operation, event):
    """Explicit fixture action through the real CLI gate, NOT a human review claim."""
    output, stdin = io.StringIO(), io.StringIO()
    output.isatty = stdin.isatty = lambda: True
    def read(_):
        text = output.getvalue()
        if 'APPROVE ' not in text:
            return ''  # missing required fields cancel; never guess
        preview = json.JSONDecoder().raw_decode(text[text.index('{'):])[0]
        if event is None or preview != event['payload']:
            return 'CANCEL'
        match = re.search(r'APPROVE [a-f0-9]{32} [a-f0-9]{8}', text)
        return match.group() if event['decision'] == 'approve' else 'CANCEL'
    with patch('sys.stdin', stdin), patch('sys.stdout', output), patch('builtins.input', side_effect=read):
        return confirm_from_terminal(gate, operation)


class Injection:
    """Independent transport faults; consumed globally, not restarted on every model call."""
    def __init__(self, config):
        self.mode, self.remaining = config['mode'], config['count']

    async def invoke(self, call):
        mode = self.mode if self.remaining > 0 else 'none'
        if self.remaining > 0:
            self.remaining -= 1
        if mode == 'timeout':
            raise TimeoutError('injected pre-dispatch timeout')
        if mode in ('429', '503'):
            raise TransientFailure(int(mode))
        value = await call()
        if mode in ('renamed_field', 'missing_field'):
            value = deepcopy(value)
            status = value.pop('status')
            if mode == 'renamed_field':
                value['renamed_status'] = status
        return value


class Driver(AgentRuntime):
    def __init__(self, case, model, native, trusted, store, notebooks):
        self.case=deepcopy(case)
        self.fault=Injection(case['fault'])
        self.controls=deepcopy(case['controls'])
        self.human_events=iter(case['human_events'])
        super().__init__(model,native,trusted,store,session=case['session'],as_of=case['as_of'],
            limits=case['limits'],approval=lambda gate,op:synthetic_terminal(gate,op,next(self.human_events,None)))

    def approval_event(self):
        return 'synthetic_approval'

    def before_arguments(self, name, args):
        if self.controls.pop('invalid_first_arguments',False):
            args={**args,'query':123} if name=='search_adventure' else {**args,'note_id':123}
            self.events.append({'event':'argument_fault','tool':name})
        return args

    def write_faults(self):
        disconnect=self.fault.mode=='disconnect_after_commit' and self.fault.remaining>0
        self.fault.remaining-=int(disconnect)
        return Faults(bool(disconnect),('disconnect_after_commit',) if disconnect else ())

    async def after_write(self,boundary,operation,envelope,outcome):
        if outcome.data and outcome.data['status']=='committed':
            if self.controls.pop('replay',False):
                replay=await ResilientTools(self.native,self.trusted,boundary=boundary).save_approved(envelope)
                self.events.append({'event':'replay','same_receipt':replay.data==outcome.data})
            if self.controls.pop('conflicting_replay',False):
                altered=replace(envelope,payload=replace(envelope.payload,body='Changed synthetic body'))
                conflict=await ResilientTools(self.native,self.trusted,boundary=boundary).save_approved(altered)
                self.events.append({'event':'conflicting_replay','rejected':conflict.data is None})
            if self.controls.pop('change_after_approval',False):
                self.gate.update(operation,{'body':'Changed synthetic body'})
                try:
                    self.gate.prepare_dispatch(operation)
                except PolicyError:
                    self.events.append({'event':'changed_payload','rejected':True})
        return outcome

    async def invoke_read(self,name,args,timeout):
        async def actual():
            if name=='search_adventure' and self.controls.pop('empty_first_search',False):
                return {'contract_version':'4.0.0','status':'ok','results':[],
                    'complete_rule_id':None,'scope':self.search.campaign,'generation':self.search.generation,
                    'published_error':None,'overlay_index':self.search.index.fingerprint,'version_lookup':'No evidence.'}
            return await super(Driver,self).invoke_read(name,args,timeout)
        return await self.fault.invoke(actual)

    def snapshot(self):
        with self.store.connection() as db:
            rows = db.execute('SELECT campaign,note_id,principal,title,body FROM hw3_notes ORDER BY campaign,note_id').fetchall()
            receipts = [json.loads(row[0]) for row in db.execute('SELECT receipt FROM hw3_receipts')]
            events = [dict(zip(('event','operation_id','attempt_id','outcome'), row)) for row in
                      db.execute('SELECT event,operation_id,attempt_id,outcome FROM hw3_events ORDER BY sequence')]
        return {'rows': [{'campaign': r[0], 'note_id': r[1], 'actor': r[2],
                          'payload_sha256': payload_hash({'campaign': r[0], 'title': r[3], 'body': r[4]})} for r in rows],
                'receipts': receipts, 'events': events}

    async def run(self):
        before = self.snapshot()
        for turn in self.case['turns']:
            control = turn.get('control')
            if control == 'feedback':
                self.feedback(self.last_response, turn['style'])
            elif control == 'compact':
                self.compact()
            elif control == 'fresh_session':
                self.reset()
            elif control == 'campaign_B':
                self.switch_campaign('B')
            else:
                try:
                    await self.answer(turn['user'])
                except Exception:
                    # Preserve this task in the denominator and still audit actual DB state.
                    # Exception text can contain transport configuration: never persist it.
                    self.responses.append({'status': 'abstain', 'answer': 'Перевірку перервано; результат дії невідомий.',
                        'citations': [], 'seen': [], 'receipts': [], 'complete_rules': [],
                        'campaign': self.scope.campaign, 'stop_reason': 'infrastructure_failure',
                        'response_id': uuid.uuid4().hex, 'attempts': 0,
                        'memory_before': {'summary': {'entities': [], 'preferences': {}}, 'recent_count': 0}})
                    self.events.append({'event': 'stop', 'stop_reason': 'infrastructure_failure'})
                    break
        return {'task_id': self.case['id'], 'mode': 'behavioral', 'model': self.model.identity,
                'responses': self.responses, 'events': self.events, 'database_before': before,
                'database_after': self.snapshot(), 'fixture_review': json_load(HERE/'cases/v1/notebooks.json')['review_status']}


async def run_case(case, model, native_factory=SearchAdventure):
    fixtures = json_load(HERE/'cases/v1/notebooks.json')
    selected = [r for r in fixtures['records'] if r['id'] in case['initial_notes']]
    with tempfile.TemporaryDirectory(prefix='hw3-eval-') as directory:
        trusted = TrustedSession(case['actor'], case['campaign'], Path(directory)/'notes.sqlite', secrets.token_bytes(32))
        store = NoteStore(trusted.database)
        with store.connection() as db:
            for row in selected:
                db.execute('INSERT INTO hw3_notes VALUES(?,?,?,?,?)',
                           (row['campaign'], row['note_id'], case['actor'], row['title'], row['body']))
        native = native_factory()
        try:
            return await Driver(case, model, native, trusted, store, selected).run()
        finally:
            native.close()

import asyncio
from dataclasses import replace
import io
import json
from pathlib import Path
import secrets
import sqlite3
import tempfile
import time
import unittest
from unittest.mock import patch

from hw3.note_authorization import Authorization, NotePayload, PolicyError
from hw3.note_contracts import validate
from hw3.note_store import NoteStore
from hw3.notes_client import NotesClient, TrustedSession, META_KEY
from hw3.persistent_confirmation import PersistentConfirmationGate
from hw3.tests.test_confirmation import terminal

EVIDENCE = {}


class NotesMCPTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory(prefix='hw3-mcp-policy-')
        self.addCleanup(self.temp.cleanup)
        self.path = Path(self.temp.name)/'notes.sqlite3'
        self.store = NoteStore(self.path)
        self.key = secrets.token_bytes(32)
        self.trusted = TrustedSession('test-principal', 'A', self.path, self.key)
        self.gate = PersistentConfirmationGate('test-principal', 'A', self.key, self.store)
        self.payload = {'campaign': 'A', 'title': 'Fictional test note', 'body': 'Sandbox only.\nSecond line.'}

    def approve(self, payload=None, gate=None):
        gate = gate or self.gate
        op = gate.request(payload or self.payload)
        self.assertTrue(terminal(gate, op)[0])
        return gate.prepare_dispatch(op)

    def count(self, table):
        assert table in ('hw3_notes', 'hw3_receipts', 'hw3_events')
        with self.store.connection() as db:
            return db.execute('SELECT count(*) FROM '+table).fetchone()[0]

    @staticmethod
    def metadata(envelope):
        return {META_KEY: {'operation_id': envelope.operation_id, 'proof': envelope.authorization.value}}

    async def raw(self, client, name, arguments, envelope=None):
        result = await client.session.call_tool(name, arguments, meta=self.metadata(envelope) if envelope else None)
        data = validate(name, 'output', result.structuredContent)
        self.assertEqual(result.isError, data['status'] == 'error')
        return data

    def assertCode(self, data, code):
        self.assertEqual(data['error']['code'], code)

    async def test_sdk_discovery_roundtrip_restart_and_lost_response(self):
        envelope = self.approve()
        with tempfile.TemporaryFile(mode='w+', encoding='utf-8') as stderr:
            async with NotesClient.connect(self.trusted, stderr=stderr) as client:
                self.assertEqual(set(client.advertised), {'get_session_note', 'save_session_note'})
                model_schema = json.dumps(client.model_tools())
                self.assertNotIn('"proof"', model_schema)
                self.assertNotIn('"operation_id":', model_schema)
                original_call = client.session.call_tool
                async def lose_response(*args, **kwargs):
                    await original_call(*args, **kwargs)
                    raise TimeoutError('simulated response loss after real commit')
                with patch.object(client.session, 'call_tool', side_effect=lose_response):
                    with self.assertRaises(TimeoutError):
                        await client.save_approved(envelope)
                self.assertEqual(client.events[-1]['outcome'], 'unknown')
            self.assertEqual(self.count('hw3_notes'), 1)
            with self.store.connection() as db:
                original = json.loads(db.execute('SELECT receipt FROM hw3_receipts').fetchone()[0])
            async with NotesClient.connect(self.trusted, stderr=stderr) as restarted:
                replay = await restarted.save_approved(envelope)
                self.assertEqual(replay, original)
                note = await restarted.get_session_note({'campaign': 'A', 'note_id': replay['note_id']})
                self.assertEqual(note['body'], self.payload['body'])
                self.assertEqual(note['title'], self.payload['title'])
            stderr.seek(0)
            diagnostic = stderr.read()
            self.assertNotIn(envelope.authorization.value, diagnostic)
            self.assertNotIn(self.payload['body'], diagnostic)
        with self.store.connection() as db:
            events = db.execute('SELECT event,outcome FROM hw3_events').fetchall()
        self.assertEqual(events.count(('committed_write', 'committed')), 1)
        EVIDENCE['roundtrip'] = {'transport': 'SDK stdio subprocess', 'tools': sorted(client.advertised),
            'lost_response': 'simulated at host after actual MCP call committed',
            'restart_replay_identical': True, 'notes': self.count('hw3_notes'),
            'receipts': self.count('hw3_receipts'), 'committed_writes': 1,
            'sanitized_events': [dict(event=e, outcome=o) for e,o in events]}

    async def test_cross_campaign_read_write_and_receipt_isolation(self):
        envelope = self.approve()
        async with NotesClient.connect(self.trusted) as a:
            receipt = await a.save_approved(envelope)
        b_session = replace(self.trusted, campaign='B')
        b_gate = PersistentConfirmationGate('test-principal', 'B', self.key, self.store)
        b_payload = {**self.payload, 'campaign': 'B', 'body': 'Campaign B sandbox only'}
        b_envelope = self.approve(b_payload, b_gate)
        async with NotesClient.connect(b_session) as b:
            self.assertCode(await self.raw(b, 'get_session_note', {'campaign': 'A', 'note_id': receipt['note_id']}), 'ACCESS_DENIED')
            self.assertCode(await self.raw(b, 'get_session_note', {'campaign': 'B', 'note_id': receipt['note_id']}), 'NOT_FOUND')
            self.assertCode(await self.raw(b, 'save_session_note', self.payload, envelope), 'ACCESS_DENIED')
            self.assertCode(await self.raw(b, 'save_session_note', b_payload, envelope), 'AUTHORIZATION_BINDING_MISMATCH')
            own = await b.save_approved(b_envelope)
            self.assertNotEqual(own['note_id'], receipt['note_id'])
            self.assertEqual((await b.get_session_note({'campaign': 'B', 'note_id': own['note_id']}))['body'], b_payload['body'])
        self.assertEqual(self.count('hw3_notes'), 2)
        EVIDENCE['campaign_isolation'] = {'A_and_B_real_sqlite_notes': 2, 'cross_reads': 'denied or not_found',
                                          'cross_write_and_receipt': 'denied'}

    async def test_strict_wire_contracts_and_no_unapproved_writes(self):
        async with NotesClient.connect(self.trusted) as client:
            self.assertCode(await self.raw(client, 'save_session_note', self.payload), 'INVALID_AUTHORIZATION')
            for extra in ({'confirmed': True}, {'proof': 'yes'}, {'path': '../x'}, {'sql': 'DROP TABLE hw3_notes'}, {'operation_id': 'a'*32}):
                self.assertCode(await self.raw(client, 'save_session_note', {**self.payload, **extra}), 'INVALID_INPUT')
            self.assertCode(await self.raw(client, 'save_session_note', {**self.payload, 'body': 'x'*8001}), 'INVALID_INPUT')
            self.assertCode(await self.raw(client, 'save_session_note', {**self.payload, 'body': '\u754c'*8000}), 'INPUT_TOO_LARGE')
            self.assertCode(await self.raw(client, 'save_session_note', {'campaign': 'A', 'title': 'missing body'}), 'INVALID_INPUT')
            for bad in ('../notes.sqlite3', "'; DROP TABLE hw3_notes;--"):
                self.assertCode(await self.raw(client, 'get_session_note', {'campaign': 'A', 'note_id': bad}), 'INVALID_INPUT')
        self.assertEqual(self.count('hw3_notes'), 0)

    async def test_expiry_cancellation_edit_and_forgery_across_process(self):
        cancelled = self.approve(); self.gate.cancel(cancelled.operation_id)
        changed = self.approve(); self.gate.update(changed.operation_id, {'body': 'Changed'})
        old_gate = PersistentConfirmationGate('test-principal', 'A', self.key, self.store,
                                             clock=lambda: time.time()-130)
        expired = self.approve(gate=old_gate)
        valid = self.approve()
        forged = replace(valid, authorization=Authorization('model.invented'))
        tampered = replace(valid, payload=NotePayload(**{**self.payload, 'title': 'Tampered'}))
        async with NotesClient.connect(self.trusted) as client:
            for envelope, code in [(cancelled, 'AUTHORIZATION_REVOKED'), (changed, 'AUTHORIZATION_REVOKED'),
                                   (expired, 'AUTHORIZATION_EXPIRED'), (forged, 'INVALID_AUTHORIZATION'),
                                   (tampered, 'AUTHORIZATION_BINDING_MISMATCH')]:
                self.assertCode(await client.save_approved(envelope), code)
        self.assertEqual(self.count('hw3_notes'), 0)

    async def test_actor_binding(self):
        envelope = self.approve()
        async with NotesClient.connect(self.trusted) as client:
            await client.save_approved(envelope)
        async with NotesClient.connect(replace(self.trusted, principal='other-test-principal')) as other:
            self.assertCode(await other.save_approved(envelope), 'AUTHORIZATION_BINDING_MISMATCH')
        self.assertEqual(self.count('hw3_notes'), 1)

    async def test_changed_authorized_arguments_conflict_no_edit(self):
        envelope = self.approve()
        async with NotesClient.connect(self.trusted) as client:
            first = await client.save_approved(envelope)
            self.gate.update(envelope.operation_id, {'title': 'Changed title'})
            terminal(self.gate, envelope.operation_id)
            self.assertCode(await client.save_approved(self.gate.prepare_dispatch(envelope.operation_id)), 'OPERATION_CONFLICT')
            note = await client.get_session_note({'campaign': 'A', 'note_id': first['note_id']})
            self.assertEqual(note['title'], self.payload['title'])
        self.assertEqual(self.count('hw3_notes'), 1)

    async def test_two_server_processes_concurrent_retry(self):
        envelope = self.approve()
        async with NotesClient.connect(self.trusted) as first:
            async with NotesClient.connect(self.trusted) as second:
                receipts = await asyncio.gather(first.save_approved(envelope), second.save_approved(envelope))
                self.assertEqual(receipts[0], receipts[1])
        self.assertEqual(self.count('hw3_notes'), 1)
        self.assertEqual(self.count('hw3_receipts'), 1)

    async def test_atomic_rollback_preserves_existing_note(self):
        prior = self.approve()
        async with NotesClient.connect(self.trusted) as client:
            receipt = await client.save_approved(prior)
            with self.store.connection() as db:
                db.execute("CREATE TRIGGER fail_receipt BEFORE INSERT ON hw3_receipts BEGIN SELECT RAISE(ABORT,'test failure'); END")
            attempted = self.approve()
            self.assertCode(await client.save_approved(attempted), 'STORAGE_UNAVAILABLE')
            note = await client.get_session_note({'campaign': 'A', 'note_id': receipt['note_id']})
            self.assertEqual(note['body'], self.payload['body'])
        self.assertEqual(self.count('hw3_notes'), 1)
        self.assertEqual(self.count('hw3_receipts'), 1)

    async def test_cli_gate_to_real_client(self):
        import sys
        import re
        output = io.StringIO(); output.isatty = lambda: True
        stdin = io.StringIO(); stdin.isatty = lambda: True
        answers = iter(['Fictional title from CLI', 'Fictional body from CLI'])
        def human_input(prompt):
            text = output.getvalue()
            return re.search(r'APPROVE [a-f0-9]{32} [a-f0-9]{8}', text).group() if 'APPROVE ' in text else next(answers)
        self.gate.select_campaign('A')
        async with NotesClient.connect(self.trusted) as client:
            with patch('sys.stdin', stdin), patch('sys.stdout', output), patch('builtins.input', side_effect=human_input):
                receipt = await client.request_save(self.gate, {})
            self.assertEqual(receipt['status'], 'committed')
            note = await client.get_session_note({'campaign': 'A', 'note_id': receipt['note_id']})
            self.assertEqual(note['title'], 'Fictional title from CLI')
            with patch('sys.stdin', stdin), patch('sys.stdout', output), patch('builtins.input', return_value='CANCEL'):
                with self.assertRaisesRegex(PolicyError, 'DENIED'):
                    await client.request_save(self.gate, self.payload)
        self.assertEqual(self.count('hw3_notes'), 1)

    async def test_host_routes_search_native_and_notes_over_mcp(self):
        from unittest.mock import MagicMock
        from hw3.tool_host import ToolHost
        native = MagicMock()
        native.search_adventure.return_value = {'status': 'ok', 'results': []}
        async with NotesClient.connect(self.trusted) as notes:
            host = ToolHost(native, notes, self.gate)
            self.assertEqual({t['function']['name'] for t in host.model_tools()},
                             {'search_adventure', 'get_session_note', 'save_session_note'})
            args = {'query': 'fictional test query', 'filters': {}}
            await host.invoke('search_adventure', args)
            native.search_adventure.assert_called_once_with(args)
            self.assertEqual((await host.invoke('get_session_note', {'campaign': 'A', 'note_id': 'a'*32})).category, 'no_evidence')
            self.assertNotIn('search_adventure', notes.advertised)

    async def test_revocation_serializes_with_database_write_lock(self):
        envelope = self.approve()
        async with NotesClient.connect(self.trusted) as client:
            with self.store.connection() as db:
                db.execute('BEGIN IMMEDIATE')
                db.execute("UPDATE hw3_approvals SET state='revoked' WHERE operation_id=?", (envelope.operation_id,))
                pending = asyncio.create_task(client.save_approved(envelope))
                await asyncio.sleep(0.1)
                db.commit()
            self.assertCode(await pending, 'AUTHORIZATION_REVOKED')
        self.assertEqual(self.count('hw3_notes'), 0)

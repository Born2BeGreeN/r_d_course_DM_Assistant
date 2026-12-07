import asyncio
from dataclasses import replace
import json
from pathlib import Path
import secrets
import tempfile
import time
import unittest
from unittest.mock import Mock

from hw3.failure_boundary import Category, FailureBoundary, Faults, RunBudget, TransientFailure
from hw3.note_contracts import failure
from hw3.note_store import NoteStore
from hw3.notes_client import TrustedSession
from hw3.persistent_confirmation import PersistentConfirmationGate
from hw3.resilient_tools import ResilientTools
from hw3.tests.test_agent import result, calls, final, ScriptedAdapter
from hw3.tests.test_confirmation import terminal

EVIDENCE = {}
ARGS = {'query': 'private fictional query', 'filters': {}}


class FakeClock:
    def __init__(self): self.now = 0
    def __call__(self): return self.now
    async def sleep(self, seconds): self.now += seconds


class FailureTests(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        self.clock = FakeClock()
        self.budget = RunBudget(10, max_attempts=6, clock=self.clock)
        self.boundary = FailureBoundary(self.budget, per_call=5, backoff=0.25, sleep=self.clock.sleep)

    async def test_malformed_response_is_never_evidence(self):
        for fault in ('missing_field', 'renamed_field'):
            boundary = FailureBoundary(self.budget, faults=Faults(True, (fault,)))
            async def invoke(timeout, attempt): return result()
            out = await boundary.call('search_adventure', ARGS, invoke)
            self.assertEqual(out.category, Category.PERMANENT)
            self.assertIsNone(out.data)
            self.assertEqual(out.attempts, 1)
            self.assertNotIn('Synthetic fixture', out.model_text)
        EVIDENCE['malformed_response'] = {'result': out.summary(), 'events': boundary.events}

    async def test_timed_out_search_is_not_empty_search(self):
        async def search(timeout, attempt):
            self.clock.now += timeout
            return result()
        out = await self.boundary.call('search_adventure', ARGS, search)
        self.assertEqual(out.category, Category.TIMEOUT)
        self.assertIsNone(out.data)
        self.assertEqual(out.attempts, 1)
        EVIDENCE['timed_out_search'] = {'result': out.summary(), 'events': self.boundary.events}

    async def test_recovered_503_and_429_with_deterministic_backoff(self):
        for status in ('429', '503'):
            boundary = FailureBoundary(self.budget, sleep=self.clock.sleep, backoff=0.25,
                                       faults=Faults(True, (status,)))
            observed = []
            async def invoke(timeout, attempt):
                observed.append(attempt)
                return result()
            out = await boundary.call('search_adventure', ARGS, invoke)
            self.assertIsNone(out.category)
            self.assertEqual(out.final_outcome, 'recovered')
            self.assertEqual(out.attempts, 2)
            self.assertEqual(observed, [2])
        self.assertEqual(self.clock.now, 0.5)
        EVIDENCE['recovered_503'] = {'result': out.summary(), 'events': boundary.events}

    async def test_permanent_denial_never_retries(self):
        attempts = []
        async def denied(timeout, attempt):
            attempts.append(attempt)
            return failure('ACCESS_DENIED')
        out = await self.boundary.call('get_session_note', {'campaign': 'A', 'note_id': 'a'*32}, denied)
        self.assertEqual(out.category, Category.DENIED)
        self.assertEqual(attempts, [1])
        self.assertEqual(self.clock.now, 0)
        EVIDENCE['permanent_denial'] = {'result': out.summary(), 'events': self.boundary.events}

    async def test_empty_search_requires_valid_output(self):
        async def empty(timeout, attempt): return result(empty=True)
        out = await self.boundary.call('search_adventure', ARGS, empty)
        self.assertEqual(out.category, Category.NO_EVIDENCE)
        async def disconnected(timeout, attempt): raise ConnectionError('private wire detail')
        out = await self.boundary.call('search_adventure', ARGS, disconnected)
        self.assertEqual(out.category, Category.TRANSIENT)
        self.assertNotIn('private wire detail', json.dumps(self.boundary.events))

    async def test_invalid_input_recoverable_text_without_dispatch(self):
        invoked = []
        async def invoke(timeout, attempt): invoked.append(True); return result()
        out = await self.boundary.call('search_adventure', {**ARGS, 'path': 'private/path'}, invoke)
        self.assertEqual(out.category, Category.INVALID_INPUT)
        self.assertIn('Correct the arguments', out.model_text)
        self.assertFalse(invoked)
        corrected = await self.boundary.call('search_adventure', ARGS, invoke)
        self.assertIsNone(corrected.category)

    async def test_attempt_budget_is_shared_across_calls_and_retries(self):
        self.budget.max_attempts = 3
        async def unavailable(timeout, attempt): raise TransientFailure(503)
        await self.boundary.call('search_adventure', ARGS, unavailable)
        out = await self.boundary.call('search_adventure', ARGS, unavailable)
        self.assertEqual(self.budget.attempts, 3)
        self.assertTrue(out.stop)
        again = await self.boundary.call('search_adventure', ARGS, unavailable)
        self.assertEqual(again.attempts, 0)

    async def test_total_deadline_includes_backoff_and_previous_work(self):
        self.budget.deadline = 0.6
        async def unavailable(timeout, attempt):
            self.clock.now += 0.4
            raise TransientFailure(503)
        out = await self.boundary.call('search_adventure', ARGS, unavailable)
        self.assertEqual(out.attempts, 1)
        self.assertTrue(out.stop)
        self.assertEqual(self.clock.now, 0.4)

    async def test_timeout_wait_is_dependency_injected(self):
        async def injected_wait(coro, timeout):
            coro.close()
            self.clock.now += timeout
            raise TimeoutError()
        boundary = FailureBoundary(self.budget, per_call=2, wait=injected_wait)
        async def must_not_dispatch(timeout, attempt): self.fail('must not dispatch')
        out = await boundary.call('search_adventure', ARGS, must_not_dispatch)
        self.assertEqual(out.category, Category.TIMEOUT)
        self.assertEqual(self.clock.now, 2)

    async def test_faults_disabled_by_default_and_finite_config(self):
        self.assertEqual(Faults().at(1), 'none')
        with self.assertRaises(ValueError): Faults(False, ('503',))
        with self.assertRaises(ValueError): FailureBoundary(self.budget, retries=100)
        with self.assertRaises(ValueError): FailureBoundary(self.budget, per_call=float('inf'))

    async def test_idempotency_conflict_not_retried(self):
        async def conflict(timeout, attempt): return failure('OPERATION_CONFLICT')
        out = await self.boundary.call('save_session_note', {'campaign': 'A', 'title': 'T', 'body': 'B'},
                                       conflict, operation_id='b'*32)
        self.assertEqual(out.category, Category.CONFLICT)
        self.assertEqual(out.attempts, 1)

    async def test_write_timeout_replay_keeps_operation_and_payload(self):
        from hw3.note_authorization import payload_hash
        payload = {'campaign': 'A', 'title': 'T', 'body': 'PRIVATE_BODY'}
        op = 'b'*32
        receipt = {'contract_version': '3.0.0', 'status': 'committed', 'operation_id': op,
                   'principal': 'test-principal', 'campaign': 'A', 'payload_sha256': payload_hash(payload),
                   'note_id': 'c'*32, 'committed_at': 1000}
        attempts = []
        async def replay(timeout, attempt):
            attempts.append((op, dict(payload)))
            if attempt == 1: raise TimeoutError()
            return receipt
        out = await self.boundary.call('save_session_note', payload, replay, operation_id=op)
        self.assertEqual(attempts, [(op, payload), (op, payload)])
        self.assertEqual(out.data, receipt)
        self.assertEqual(out.final_outcome, 'recovered')

    async def test_unknown_write_followed_by_denial_remains_unknown(self):
        async def invoke(timeout, attempt):
            if attempt == 1: raise TimeoutError()
            return failure('AUTHORIZATION_EXPIRED')
        out = await self.boundary.call('save_session_note', {'campaign': 'A', 'title': 'T', 'body': 'B'},
                                       invoke, operation_id='b'*32)
        self.assertEqual(out.final_outcome, 'unknown_write')
        self.assertIsNone(out.data)
        self.assertTrue(out.stop)
        self.assertTrue(self.boundary.reject('UNKNOWN_TOOL').stop)

    async def test_wrong_receipt_is_not_a_success(self):
        async def invoke(timeout, attempt):
            return {'contract_version': '3.0.0', 'status': 'committed', 'operation_id': 'f'*32,
                    'principal': 'test-principal', 'campaign': 'A', 'payload_sha256': 'e'*64,
                    'note_id': 'c'*32, 'committed_at': 1000}
        out = await self.boundary.call('save_session_note', {'campaign': 'A', 'title': 'T', 'body': 'B'},
                                       invoke, operation_id='b'*32)
        self.assertIsNone(out.data)
        self.assertEqual(out.final_outcome, 'unknown_write')


class AgentFailureTests(unittest.TestCase):
    def test_model_can_correct_invalid_input(self):
        from hw3.agent import Agent
        model = ScriptedAdapter([calls('x'*2001), calls('corrected'), final('Supported', ['chunk_fixture'])])
        search = Mock(return_value=result())
        out = Agent(model, search).run('test')
        self.assertEqual(out['stop_reason'], 'answer')
        self.assertIn('Tool error [invalid_input]', model.seen[1][-1]['content'])
        self.assertEqual(search.call_count, 1)

    def test_no_generated_facts_after_malformed_response(self):
        from hw3.agent import Agent
        model = ScriptedAdapter([calls('query'), final('Invented substitute fact')])
        out = Agent(model, Mock(return_value={'results': []})).run('test')
        self.assertEqual(out['stop_reason'], 'unsupported_answer')
        self.assertNotIn('Invented substitute fact', out['answer'])
        self.assertEqual(out['evidence_ids'], [])


class DisconnectProcessTests(unittest.IsolatedAsyncioTestCase):
    async def scenario(self, retries):
        with tempfile.TemporaryDirectory(prefix='hw3-fault-test-') as directory:
            path = Path(directory)/'notes.sqlite3'
            store = NoteStore(path)
            key = secrets.token_bytes(32)
            trusted = TrustedSession('test-principal', 'A', path, key)
            gate = PersistentConfirmationGate(trusted.principal, 'A', key, store)
            op = gate.request({'campaign': 'A', 'title': 'Private fictional title', 'body': 'PRIVATE_TEST_BODY'})
            terminal(gate, op)
            envelope = gate.prepare_dispatch(op)
            boundary = FailureBoundary(RunBudget(time.monotonic()+20), per_call=15, retries=retries,
                                       faults=Faults(True, ('disconnect_after_commit',)))
            tools = ResilientTools(None, trusted, boundary=boundary)
            out = await tools.save_approved(envelope)
            with store.connection() as db:
                receipt = json.loads(db.execute('SELECT receipt FROM hw3_receipts').fetchone()[0])
                count = db.execute('SELECT count(*) FROM hw3_notes').fetchone()[0]
                events = db.execute('SELECT event,outcome FROM hw3_events').fetchall()
            self.assertEqual(count, 1)
            self.assertEqual(events.count(('committed_write', 'committed')), 1)
            logged = json.dumps(boundary.events)
            for secret in (envelope.authorization.value, 'PRIVATE_TEST_BODY', 'Private fictional title'):
                self.assertNotIn(secret, logged)
            self.assertEqual({e['operation_id'] for e in boundary.events}, {op})
            if retries:
                self.assertIsNone(out.category)
                self.assertEqual(out.data, receipt)
                self.assertEqual(out.final_outcome, 'recovered')
                self.assertEqual(out.attempts, 2)
            else:
                self.assertEqual(out.final_outcome, 'unknown_write')
                self.assertTrue(out.stop)
                self.assertIsNone(out.data)
                self.assertIn('невідомий', out.model_text)
                again = await tools.save_approved(envelope)
                self.assertEqual(again.attempts, 0)
                self.assertTrue(again.stop)
            return {'result': out.summary(), 'events': boundary.events, 'sqlite_note_count': count,
                    'sqlite_events': [{'event':e,'outcome':o} for e,o in events],
                    'committed_writes': 1, 'fault': 'real os._exit(86) after commit before MCP reply',
                    'receipt_matches_original': out.data == receipt if retries else None}

    async def test_actual_disconnect_restart_reconciles_original_operation(self):
        EVIDENCE['disconnect_recovered'] = await self.scenario(1)

    async def test_actual_disconnect_terminal_unknown_write_stops_run(self):
        EVIDENCE['disconnect_terminal'] = await self.scenario(0)

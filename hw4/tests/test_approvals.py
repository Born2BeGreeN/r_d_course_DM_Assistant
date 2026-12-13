import os
import secrets
import tempfile
import time
import unittest
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from hw3.failure_boundary import RunBudget
from hw3.note_store import NoteStore
from hw3.notes_client import NotesClient, TrustedSession
from hw4.approvals import ApprovalBook, ApprovalError, HumanDecision, stage_preview
from hw4.service import BlockingPool


class HumanApprovals(unittest.IsolatedAsyncioTestCase):
    def setUp(self):
        directory = self.enterContext(tempfile.TemporaryDirectory())
        database = Path(directory)/'notes.sqlite3'
        self.trusted = TrustedSession('operator', 'A', database, secrets.token_bytes(32))
        self.store = NoteStore(database)
        self.now = time.time()
        blocking = BlockingPool()
        self.addAsyncCleanup(blocking.close)
        self.book = ApprovalBook(self.trusted, self.store, 'owned-session', blocking, clock=lambda: self.now)
        self.payload = {'campaign': 'A', 'title': 'Camp', 'body': 'Day one'}
        self.book.propose(self.payload)
        self.preview = self.book.previews().previews[0]
        self.decision = HumanDecision(campaign='A', session_id='owned-session',
                                      payload=self.payload, preview_token=self.preview.preview_token)

    async def decide(self, action='confirm', actor=None, operation=None, decision=None):
        return await self.book.decide(actor or self.trusted, operation or self.preview.operation_id,
                                      decision or self.decision, action)

    def counts(self):
        with self.store.connection() as db:
            return tuple(db.execute(f'SELECT COUNT(*) FROM {table}').fetchone()[0]
                         for table in ('hw3_approvals', 'hw3_notes', 'hw3_receipts'))

    async def test_human_approval_and_retry_use_one_durable_receipt(self):
        self.assertEqual(self.counts(), (0, 0, 0))
        with patch.object(NotesClient, 'connect', wraps=NotesClient.connect) as connect:
            result = await self.decide()
            self.assertEqual('committed', result.status)
            self.assertEqual(result, await self.decide())
            self.assertEqual([os.devnull, os.devnull],
                             [launch.kwargs['stderr'].name for launch in connect.call_args_list])
        self.assertEqual(self.counts(), (1, 1, 1))
        self.assertEqual([], self.book.previews().previews)
        with self.assertRaisesRegex(ApprovalError, 'approval_conflict'):
            await self.decide('cancel')

    async def test_cancel_is_final_and_replayable(self):
        self.assertEqual('cancelled', (await self.decide('cancel')).status)
        self.assertEqual('cancelled', (await self.decide('cancel')).status)
        with self.assertRaisesRegex(ApprovalError, 'approval_conflict'):
            await self.decide()
        self.assertEqual(self.counts(), (0, 0, 0))

    async def test_payload_actor_session_token_and_operation_are_bound(self):
        for actor in [SimpleNamespace(principal='someone', campaign='A'),
                      SimpleNamespace(principal='operator', campaign='B')]:
            with self.assertRaisesRegex(ApprovalError, 'approval_denied'):
                await self.decide(actor=actor)
        for changes in [dict(session_id='foreign-session'), dict(preview_token='0'*48),
                        dict(campaign='B')]:
            with self.assertRaisesRegex(ApprovalError, 'approval_denied'):
                await self.decide(decision=self.decision.model_copy(update=changes))
        with self.assertRaisesRegex(ApprovalError, 'approval_denied'):
            await self.decide(operation='0'*32)
        for key, value in [('title', 'Other'), ('body', 'Modified'), ('campaign', 'B')]:
            changed = self.decision.payload.model_copy(update={key: value})
            with self.assertRaisesRegex(ApprovalError, 'approval_conflict'):
                await self.decide(decision=self.decision.model_copy(update={'payload': changed}))
        with self.assertRaisesRegex(ApprovalError, 'approval_denied'):
            self.book.propose({**self.payload, 'campaign': 'B'})
        with self.assertRaisesRegex(ApprovalError, 'invalid_request'):
            self.book.propose({**self.payload, 'confirmed': True})
        self.assertEqual(self.counts(), (0, 0, 0))

    async def test_expired_operation_cannot_be_approved(self):
        self.now = self.preview.expires_at
        with self.assertRaisesRegex(ApprovalError, 'approval_expired'):
            await self.decide()
        self.assertEqual([], self.book.previews().previews)
        self.assertEqual(self.counts(), (0, 0, 0))

    def test_staging_honors_run_deadline_and_attempt_limit(self):
        runtime = SimpleNamespace(http_approvals=self.book)
        budget = RunBudget(time.monotonic()+10, max_attempts=1)
        boundary = SimpleNamespace(budget=budget)
        stage_preview(runtime, self.payload, boundary)
        self.assertEqual(1, budget.attempts)
        with self.assertRaisesRegex(ApprovalError, 'approval_denied'):
            stage_preview(runtime, self.payload, boundary)
        expired = SimpleNamespace(budget=RunBudget(time.monotonic()-1))
        with self.assertRaisesRegex(ApprovalError, 'approval_denied'):
            stage_preview(runtime, self.payload, expired)
        self.assertEqual(2, len(self.book.previews().previews))
        self.assertEqual(self.counts(), (0, 0, 0))

    async def test_replay_after_lost_commit_acknowledgement(self):
        save = NotesClient.save_approved
        async def lost_ack(client, envelope):
            await save(client, envelope)
            raise RuntimeError('lost acknowledgement')
        with patch.object(NotesClient, 'save_approved', lost_ack):
            recovered = await self.decide()
            self.assertEqual('committed', recovered.status)
            self.assertRegex(recovered.note_id, '^[a-f0-9]{32}$')
        with self.assertRaisesRegex(ApprovalError, 'approval_conflict'):
            await self.decide('cancel')
        self.assertEqual(recovered, await self.decide())
        self.assertEqual(self.counts(), (1, 1, 1))

    async def test_uncertain_dispatch_without_verified_receipt_is_visible(self):
        async def no_ack(client, envelope):
            raise RuntimeError('synthetic unavailable channel')
        with patch.object(NotesClient, 'save_approved', no_ack):
            with self.assertRaisesRegex(ApprovalError, 'unknown_write') as raised:
                await self.decide()
        self.assertEqual(503, raised.exception.status)
        self.assertEqual(self.counts(), (1, 0, 0))

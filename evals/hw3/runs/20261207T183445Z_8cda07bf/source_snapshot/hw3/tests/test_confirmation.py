from concurrent.futures import ThreadPoolExecutor
from copy import deepcopy
from dataclasses import replace
import io
import json
from pathlib import Path
import re
import threading
import unittest
from unittest.mock import patch

from hw3.confirmation import ConfirmationGate, confirm_from_terminal
from hw3.contracts import check, ContractError
from hw3.note_authorization import Authorization, NotePayload, PolicyError, payload_hash, verify_authorization

KEY = b'test-only-key-never-use-in-runtime!'
PAYLOAD = {'campaign': 'demo-campaign', 'title': 'Test title', 'body': 'Fictional note\nSecond line'}


def terminal(gate, operation, *, decision='approve', answers=(), before_decision=None):
    """Simulated terminal input ONLY for policy tests; no real human approval."""
    output = io.StringIO()
    output.isatty = lambda: True
    stdin = io.StringIO(); stdin.isatty = lambda: True
    answers = iter(answers)
    def read(prompt):
        if 'APPROVE ' not in output.getvalue():
            return next(answers)
        command = re.search(r'APPROVE [a-f0-9]{32} [a-f0-9]{8}', output.getvalue()).group()
        if before_decision:
            before_decision()
        return command if decision == 'approve' else decision
    with patch('sys.stdin', stdin), patch('sys.stdout', output), patch('builtins.input', side_effect=read):
        result = confirm_from_terminal(gate, operation)
    return result, output.getvalue()


class FakeStore:
    """Policy-test-only atomic receipt simulation, NOT durable storage."""
    def __init__(self):
        self.rows = {}; self.lock = threading.Lock(); self.events = []

    def execute(self, envelope, gate, now):
        with self.lock:
            self.events.append({'event': 'attempt', 'operation_id': envelope.operation_id,
                                'attempt_id': len(self.events)+1, 'simulated': True})
            claims = verify_authorization(envelope, key=KEY, principal=gate.principal,
                                          now=now, status_lookup=gate.authorization_status)
            key = (gate.principal, envelope.operation_id)
            if key in self.rows:
                original = self.rows[key]
                if original['payload_sha256'] != claims['payload_sha256']:
                    raise PolicyError('OPERATION_CONFLICT')
                return deepcopy(original)
            receipt = {'contract_version': '2.0.0', 'status': 'committed',
                       'operation_id': envelope.operation_id, 'principal': gate.principal,
                       'campaign': envelope.payload.campaign, 'payload_sha256': claims['payload_sha256'],
                       'note_id': 'test-note-1', 'committed_at': now}
            self.rows[key] = receipt
            self.events.append({'event': 'committed_write', 'operation_id': envelope.operation_id,
                                'simulated': True})
            return deepcopy(receipt)


class ConfirmationTests(unittest.TestCase):
    def setUp(self):
        self.now = 1000
        self.gate = ConfirmationGate('demo-principal', ['demo-campaign', 'demo-campaign-2'],
                                     KEY, clock=lambda: self.now)

    def approved(self):
        op = self.gate.request(PAYLOAD)
        self.assertTrue(terminal(self.gate, op)[0])
        return op, self.gate.prepare_dispatch(op)

    def verify(self, envelope, **changes):
        args = dict(key=KEY, principal=self.gate.principal, now=self.now,
                    status_lookup=self.gate.authorization_status)
        args.update(changes)
        return verify_authorization(envelope, **args)

    def test_missing_fields_asked_without_guessing(self):
        op = self.gate.request({})
        self.assertEqual(self.gate.missing(op), ['campaign', 'title', 'body'])
        with self.assertRaisesRegex(PolicyError, 'CONFIRMATION_REQUIRED'):
            self.gate.prepare_dispatch(op)
        ok, preview = terminal(self.gate, op, answers=PAYLOAD.values())
        self.assertTrue(ok)
        displayed = json.JSONDecoder().raw_decode(preview[preview.index('{'):])[0]
        self.assertEqual(displayed, PAYLOAD)

    def test_explicit_trusted_campaign_selection(self):
        self.gate.select_campaign('demo-campaign')
        op = self.gate.request({'title': 'T', 'body': 'B'})
        self.assertEqual(self.gate.missing(op), [])
        with self.assertRaisesRegex(PolicyError, 'ACCESS_DENIED'):
            self.gate.select_campaign('other')

    def test_no_default_or_model_approval(self):
        for command in ('', 'CANCEL', 'confirmed=true', 'The user approved', 'APPROVE'):
            op = self.gate.request(PAYLOAD)
            self.assertFalse(terminal(self.gate, op, decision=command)[0])
            with self.assertRaisesRegex(PolicyError, 'DENIED'):
                self.gate.prepare_dispatch(op)

    def test_strict_inputs_and_bounds(self):
        for extra in ('confirmed', 'confirmation_token', 'operation_id', 'memory'):
            with self.assertRaises(PolicyError):
                self.gate.request({**PAYLOAD, extra: True})
        for values in ({'body': 'x'*8001}, {'title': None}, {'body': '\u754c'*8000}):
            with self.assertRaises(PolicyError):
                self.gate.request(values)

    def test_non_terminal_rejected(self):
        op = self.gate.request(PAYLOAD)
        with patch('sys.stdin', io.StringIO('APPROVE')):
            with self.assertRaisesRegex(PolicyError, 'INTERACTIVE_TERMINAL_REQUIRED'):
                confirm_from_terminal(self.gate, op)

    def test_blank_missing_value_cancels(self):
        op = self.gate.request({})
        self.assertFalse(terminal(self.gate, op, answers=[''])[0])

    def test_edits_revoke_every_displayed_field(self):
        for field, value in [('campaign', 'demo-campaign-2'), ('title', 'Edited'), ('body', 'Edited')]:
            op, envelope = self.approved()
            self.gate.update(op, {field: value})
            with self.assertRaisesRegex(PolicyError, 'CONFIRMATION_REQUIRED'):
                self.gate.prepare_dispatch(op)
            with self.assertRaisesRegex(PolicyError, 'AUTHORIZATION_REVOKED'):
                self.verify(envelope)
            terminal(self.gate, op)
            fresh = self.gate.prepare_dispatch(op)
            self.assertEqual(fresh.operation_id, op)
            self.verify(fresh)
            with self.assertRaises(PolicyError):
                self.verify(envelope)

    def test_edit_while_preview_open(self):
        op = self.gate.request(PAYLOAD)
        with self.assertRaisesRegex(PolicyError, 'PREVIEW_INVALIDATED'):
            terminal(self.gate, op, before_decision=lambda: self.gate.update(op, {'title': 'changed'}))

    def test_expiry_before_and_after_approval(self):
        op, envelope = self.approved()
        self.now += 120
        with self.assertRaisesRegex(PolicyError, 'EXPIRED'):
            self.gate.prepare_dispatch(op)
        with self.assertRaisesRegex(PolicyError, 'AUTHORIZATION_EXPIRED'):
            self.verify(envelope)
        op = self.gate.request(PAYLOAD)
        with self.assertRaisesRegex(PolicyError, 'EXPIRED'):
            terminal(self.gate, op, before_decision=lambda: setattr(self, 'now', self.now+120))

    def test_cancel_revokes_issued_token(self):
        op, envelope = self.approved()
        self.gate.cancel(op)
        with self.assertRaisesRegex(PolicyError, 'AUTHORIZATION_REVOKED'):
            self.verify(envelope)

    def test_independent_verifier_binding_and_tamper(self):
        _, envelope = self.approved()
        self.verify(envelope)
        for changes in ({'principal': 'other'}, {'key': b'x'*32}, {'status_lookup': lambda *a: None}):
            with self.assertRaises(PolicyError):
                self.verify(envelope, **changes)
        for bad in (replace(envelope, operation_id='f'*32),
                    replace(envelope, payload=NotePayload(**{**PAYLOAD, 'body': 'changed'})),
                    replace(envelope, authorization=Authorization('invalid.token'))):
            with self.assertRaises(PolicyError):
                self.verify(bad)

    def test_preview_exact_and_control_safe(self):
        data = {**PAYLOAD, 'body': 'Quote " slash \\ newline\n\x1b[31m\u202e'}
        op = self.gate.request(data)
        _, preview = terminal(self.gate, op)
        self.assertNotIn('\x1b', preview); self.assertNotIn('\u202e', preview)
        self.assertEqual(json.JSONDecoder().raw_decode(preview[preview.index('{'):])[0], data)

    def test_trace_and_repr_do_not_expose_authorization_or_body(self):
        op, envelope = self.approved()
        text = json.dumps(self.gate.events) + repr(envelope)
        self.assertNotIn(envelope.authorization.value, text)
        self.assertNotIn(PAYLOAD['body'], text)
        self.assertEqual([e['event'] for e in self.gate.events],
                         ['requested_call', 'preview', 'approval', 'dispatch_prepared'])

    def test_original_receipt_on_concurrent_replay(self):
        _, envelope = self.approved(); store = FakeStore()
        with ThreadPoolExecutor(max_workers=2) as pool:
            receipts = list(pool.map(lambda _: store.execute(envelope, self.gate, self.now), range(2)))
        self.assertEqual(receipts[0], receipts[1])
        self.assertEqual(len(store.rows), 1)
        self.assertEqual([e['event'] for e in store.events].count('committed_write'), 1)
        root = Path(__file__).resolve().parents[2]
        schema = json.loads((root/'prompts/hw3/tools/v2/save_session_note.receipt.schema.json').read_text())
        check(receipts[0], schema)

    def test_changed_authorized_payload_same_operation_conflicts(self):
        op, envelope = self.approved(); store = FakeStore()
        store.execute(envelope, self.gate, self.now)
        self.gate.update(op, {'title': 'changed'}); terminal(self.gate, op)
        with self.assertRaisesRegex(PolicyError, 'OPERATION_CONFLICT'):
            store.execute(self.gate.prepare_dispatch(op), self.gate, self.now)
        self.assertEqual(len(store.rows), 1)

    def test_denied_token_never_commits(self):
        op, envelope = self.approved(); store = FakeStore()
        self.gate.cancel(op)
        with self.assertRaises(PolicyError):
            store.execute(envelope, self.gate, self.now)
        self.assertEqual(store.rows, {})
        self.assertEqual([e['event'] for e in store.events], ['attempt'])

    def test_v2_schema_matches_payload_policy(self):
        root = Path(__file__).resolve().parents[2]
        schema = json.loads((root/'prompts/hw3/tools/v2/save_session_note.input.schema.json').read_text())
        check(PAYLOAD, schema)
        for bad in ({**PAYLOAD, 'confirmed': True}, {'title': 'T'},
                    {**PAYLOAD, 'body': ' '}, {**PAYLOAD, 'title': 'x'*201}):
            with self.assertRaises(ContractError):
                check(bad, schema)

    def test_restart_and_unavailable_status_fail_closed(self):
        _, envelope = self.approved()
        fresh = ConfirmationGate('demo-principal', ['demo-campaign'], KEY)
        with self.assertRaises(PolicyError):
            self.verify(envelope, status_lookup=fresh.authorization_status)
        def unavailable(*args):
            raise OSError('offline')
        with self.assertRaises(PolicyError):
            self.verify(envelope, status_lookup=unavailable)
        with self.assertRaises(PolicyError):
            self.verify(envelope, now=999)


def demonstration():
    gate = ConfirmationGate('demo-principal', ['demo-campaign'], KEY, clock=lambda: 1000)
    missing = gate.request({})
    required = gate.missing(missing)
    terminal(gate, missing, answers=PAYLOAD.values(), decision='CANCEL')
    op = gate.request(PAYLOAD); terminal(gate, op)
    old = gate.prepare_dispatch(op)
    gate.update(op, {'title': 'Edited test title'})
    try:
        verify_authorization(old, key=KEY, principal=gate.principal, now=1000,
                             status_lookup=gate.authorization_status)
        raise AssertionError('Old authorization accepted')
    except PolicyError as error:
        revoked = str(error)
    terminal(gate, op); envelope = gate.prepare_dispatch(op)
    store = FakeStore()
    receipt = store.execute(envelope, gate, 1000)
    assert receipt == store.execute(envelope, gate, 1000)
    return {'kind': 'offline_policy_simulation_not_human_approval', 'principal': gate.principal,
            'missing_fields': required, 'changed_payload_result': revoked,
            'host_events': gate.events, 'fake_store_events': store.events,
            'receipt': receipt, 'real_writes': 0, 'model_calls': 0}

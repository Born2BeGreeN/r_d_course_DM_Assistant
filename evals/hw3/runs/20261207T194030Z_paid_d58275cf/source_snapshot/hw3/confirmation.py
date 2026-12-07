from copy import deepcopy
from dataclasses import dataclass, field
import json
import secrets
import sys
import threading
import time
import uuid

from hw3.note_authorization import (ACTION, AUDIENCE, MAX_TTL, DispatchEnvelope,
                                   NotePayload, PolicyError, payload_hash,
                                   sign_authorization, validate_payload)


@dataclass
class _Pending:
    values: dict = field(repr=False)
    expires_at: int
    revision: int = 1
    state: str = 'collecting'
    preview_nonce: str | None = field(default=None, repr=False)
    preview_hash: str | None = field(default=None, repr=False)


class ConfirmationGate:
    """Trusted host state only. No method is registered as a model tool."""
    def __init__(self, principal, campaigns, signing_key, *, clock=time.time, ttl=120):
        if type(principal) is not str or not principal or len(principal) > 128:
            raise PolicyError('INVALID_PRINCIPAL')
        if type(ttl) is not int or not 1 <= ttl <= MAX_TTL:
            raise PolicyError('INVALID_TTL')
        if type(signing_key) is not bytes or len(signing_key) < 32:
            raise PolicyError('INVALID_SIGNING_KEY')
        self.principal = principal
        self.campaigns = frozenset(campaigns)
        self._key = signing_key
        self._clock, self._ttl = clock, ttl
        self._pending, self._selected_campaign = {}, None
        self._lock = threading.RLock()
        self.events = []

    def _emit(self, event, operation_id=None, **fields):
        self.events.append({'sequence': len(self.events)+1, 'event': event,
                            'operation_id': operation_id, **fields})

    def select_campaign(self, campaign):
        # Call only for an explicit trusted CLI/session selection, never from model data.
        if campaign not in self.campaigns:
            raise PolicyError('ACCESS_DENIED')
        self._selected_campaign = campaign
        self._emit('session_campaign_selected')

    def request(self, values):
        validate_payload(values, partial=True)
        values = deepcopy(values)
        if not values.get('campaign', '').strip() and self._selected_campaign is not None:
            values['campaign'] = self._selected_campaign
        if values.get('campaign', '').strip() and values['campaign'] not in self.campaigns:
            raise PolicyError('ACCESS_DENIED')
        operation_id = uuid.uuid4().hex
        with self._lock:
            self._pending[operation_id] = _Pending(values, int(self._clock()) + self._ttl)
            self._emit('requested_call', operation_id, tool=ACTION)
        return operation_id

    def _get(self, operation_id):
        pending = self._pending.get(operation_id)
        if pending is None:
            raise PolicyError('UNKNOWN_OPERATION')
        if pending.state == 'denied':
            raise PolicyError('DENIED')
        if pending.state == 'expired' or self._clock() >= pending.expires_at:
            if pending.state != 'expired':
                pending.state = 'expired'; pending.preview_nonce = None
                self._emit('approval', operation_id, outcome='expired')
            raise PolicyError('EXPIRED')
        return pending

    def missing(self, operation_id):
        with self._lock:
            return validate_payload(self._get(operation_id).values, partial=True)

    def update(self, operation_id, changes):
        validate_payload(changes, partial=True)
        with self._lock:
            pending = self._get(operation_id)
            values = {**pending.values, **changes}
            validate_payload(values, partial=True)
            if values.get('campaign', '').strip() and values['campaign'] not in self.campaigns:
                raise PolicyError('ACCESS_DENIED')
            if values != pending.values:
                pending.values = values; pending.revision += 1
                pending.state = 'collecting'; pending.preview_nonce = None; pending.preview_hash = None
                self._emit('approval', operation_id, outcome='invalidated_by_edit')

    def _preview(self, operation_id):
        with self._lock:
            pending = self._get(operation_id)
            validate_payload(pending.values)
            if pending.state == 'approved':
                raise PolicyError('ALREADY_APPROVED')
            pending.state = 'previewed'
            pending.preview_hash = payload_hash(pending.values)
            pending.preview_nonce = secrets.token_hex(4)
            self._emit('preview', operation_id, revision=pending.revision)
            return deepcopy(pending.values), pending.preview_nonce

    def cancel(self, operation_id):
        with self._lock:
            pending = self._get(operation_id)
            pending.state = 'denied'; pending.preview_nonce = None
            self._emit('approval', operation_id, outcome='denied')

    def _terminal_decision(self, operation_id, nonce, command):
        with self._lock:
            pending = self._get(operation_id)
            if (pending.state != 'previewed' or pending.preview_nonce != nonce
                    or pending.preview_hash != payload_hash(pending.values)):
                raise PolicyError('PREVIEW_INVALIDATED')
            if command != f'APPROVE {operation_id} {nonce}':
                self.cancel(operation_id)
                return False
            pending.state = 'approved'; pending.preview_nonce = None
            self._emit('approval', operation_id, outcome='approved', revision=pending.revision)
            return True

    def authorization_status(self, principal, operation_id):
        with self._lock:
            if principal != self.principal:
                return None
            try:
                pending = self._get(operation_id)
            except PolicyError:
                return None
            if pending.state != 'approved':
                return None
            return {'state': 'approved', 'revision': pending.revision,
                    'payload_sha256': payload_hash(pending.values), 'expires_at': pending.expires_at}

    def prepare_dispatch(self, operation_id):
        with self._lock:
            pending = self._get(operation_id)
            if pending.state != 'approved' or pending.preview_hash != payload_hash(pending.values):
                raise PolicyError('CONFIRMATION_REQUIRED')
            claims = {'version': '1', 'audience': AUDIENCE, 'action': ACTION,
                      'principal': self.principal, 'campaign': pending.values['campaign'],
                      'operation_id': operation_id, 'payload_sha256': payload_hash(pending.values),
                      'revision': pending.revision, 'issued_at': int(self._clock()),
                      'expires_at': pending.expires_at}
            envelope = DispatchEnvelope(operation_id, NotePayload(**pending.values),
                                        sign_authorization(claims, self._key))
            self._emit('dispatch_prepared', operation_id)
            return envelope


def confirm_from_terminal(gate, operation_id):
    # This is a separate control channel. Never pass model text, documents or memory here.
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise PolicyError('INTERACTIVE_TERMINAL_REQUIRED')
    labels = {'campaign': 'Кампанія', 'title': 'Заголовок', 'body': 'Текст нотатки'}
    try:
        for name in gate.missing(operation_id):
            value = input(labels[name] + ' (обов’язково, порожнє значення скасовує): ')
            if not value.strip():
                gate.cancel(operation_id)
                return False
            gate.update(operation_id, {name: value})
        values, nonce = gate._preview(operation_id)
        preview = json.dumps(values, ensure_ascii=False, indent=2)
        # Escape directional format controls so note content cannot spoof the preview.
        for code in (*range(0x202a, 0x202f), *range(0x2066, 0x206a), 0x200e, 0x200f, 0x061c):
            preview = preview.replace(chr(code), '\\u' + f'{code:04x}')
        print('Точний payload у JSON (escape-послідовності позначають символи):')
        print(preview)
        print('Operation ID: ' + operation_id)
        print(f'Для схвалення окремо введіть: APPROVE {operation_id} {nonce}')
        print('Будь-який інший ввід, зокрема Enter або CANCEL, скасовує дію.')
        return gate._terminal_decision(operation_id, nonce, input('Рішення: '))
    except (EOFError, KeyboardInterrupt):
        try:
            gate.cancel(operation_id)
        except PolicyError:
            pass
        return False


def main():
    import argparse
    parser = argparse.ArgumentParser()
    parser.add_argument('--demo', action='store_true', required=True)
    parser.parse_args()
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise SystemExit('Демо потребує інтерактивного термінала; piped approval заборонено.')
    gate = ConfirmationGate('demo-principal', ['demo-campaign', 'demo-campaign-2'], secrets.token_bytes(32))
    print('Демо: лише тестовий principal і вигадані нотатки. Сховище та MCP не підключені.')
    selection = input('Явно виберіть demo-campaign / demo-campaign-2 або Enter без поточної кампанії: ')
    if selection:
        gate.select_campaign(selection)
    operation_id = gate.request({})
    try:
        approved = confirm_from_terminal(gate, operation_id)
        print('Схвалено. Реальний запис вимкнений; authorization не виводиться.' if approved else 'Скасовано. Запису немає.')
    except PolicyError as error:
        print('Дію заблоковано: ' + str(error))
    print(json.dumps(gate.events, ensure_ascii=False, indent=2))


if __name__ == '__main__':
    main()

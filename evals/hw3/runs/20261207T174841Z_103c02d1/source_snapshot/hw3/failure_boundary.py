import asyncio
from dataclasses import dataclass, field
from enum import StrEnum
import json
import math
import time
import uuid
from copy import deepcopy

from hw3.contracts import ROOT, validate as validate_search
from hw3.note_contracts import validate as validate_note


class Category(StrEnum):
    INVALID_INPUT = 'invalid_input'
    DENIED = 'access_approval_denied'
    NO_EVIDENCE = 'no_evidence'
    CONFLICT = 'revision_idempotency_conflict'
    TIMEOUT = 'timeout'
    TRANSIENT = 'transient_transport_failure'
    PERMANENT = 'permanent_failure'


class TransientFailure(Exception):
    def __init__(self, status):
        self.status = status
        super().__init__('Transient transport failure')


def category_for_code(code):
    if code in {'INVALID_INPUT', 'INPUT_TOO_LARGE', 'QUERY_TOO_LONG', 'MISSING_FIELDS'}:
        return Category.INVALID_INPUT
    if code in {'ACCESS_DENIED', 'DENIED', 'EXPIRED', 'CONFIRMATION_REQUIRED', 'PREVIEW_INVALIDATED',
                'INVALID_AUTHORIZATION', 'AUTHORIZATION_BINDING_MISMATCH', 'AUTHORIZATION_EXPIRED',
                'AUTHORIZATION_REVOKED', 'INTERACTIVE_TERMINAL_REQUIRED'}:
        return Category.DENIED
    if code == 'NOT_FOUND':
        return Category.NO_EVIDENCE
    if code in {'OPERATION_CONFLICT', 'REVISION_CONFLICT', 'SCOPE_CONFLICT'}:
        return Category.CONFLICT
    if code in {'WORKER_TIMEOUT', 'TOOL_TIMEOUT'}:
        return Category.TIMEOUT
    if code == 'WORKER_FAILED':
        return Category.TRANSIENT
    return Category.PERMANENT


def category_for_exception(error):
    if isinstance(error, BaseExceptionGroup):
        categories = [category_for_exception(e) for e in error.exceptions]
        # Mixed/unknown failures are not assumed transient.
        return categories[0] if categories and len(set(categories)) == 1 else Category.PERMANENT
    if isinstance(error, TimeoutError):
        return Category.TIMEOUT
    if isinstance(error, TransientFailure):
        return Category.TRANSIENT if error.status in (429, 503) else Category.PERMANENT
    if isinstance(error, (ConnectionError, BrokenPipeError, EOFError)):
        return Category.TRANSIENT
    # Pinned MCP SDK uses CONNECTION_CLOSED=-32000 and HTTP 408 for request timeout.
    code = getattr(getattr(error, 'error', None), 'code', None)
    if code == -32000:
        return Category.TRANSIENT
    if code == 408:
        return Category.TIMEOUT
    if code in (429, 503):
        return Category.TRANSIENT
    if type(error).__name__ in {'EndOfStream', 'ClosedResourceError', 'BrokenResourceError'}:
        return Category.TRANSIENT
    return category_for_code(str(error)) if type(error).__name__ == 'PolicyError' else Category.PERMANENT


@dataclass(frozen=True)
class Faults:
    enabled: bool = False
    plan: tuple = ()

    def __post_init__(self):
        allowed = {'timeout', '429', '503', 'renamed_field', 'missing_field', 'disconnect_after_commit', 'none'}
        if type(self.enabled) is not bool or any(x not in allowed for x in self.plan):
            raise ValueError('Invalid FAULTS configuration')
        if self.plan and not self.enabled:
            raise ValueError('FAULTS must be explicitly enabled')

    def at(self, attempt):
        return self.plan[attempt-1] if self.enabled and attempt <= len(self.plan) else 'none'


@dataclass
class RunBudget:
    deadline: float
    max_attempts: int = 6
    clock: object = time.monotonic
    attempts: int = 0
    stopped: bool = False
    unknown_write: bool = False
    run_id: str = field(default_factory=lambda: uuid.uuid4().hex)

    def __post_init__(self):
        if not math.isfinite(self.deadline) or type(self.max_attempts) is not int or self.max_attempts < 1:
            raise ValueError('Invalid run budget')


@dataclass(frozen=True)
class Outcome:
    category: Category | None
    data: dict | None = field(default=None, repr=False)
    model_text: str = ''
    final_outcome: str = 'terminal'
    stop: bool = False
    attempts: int = 0
    correlation_id: str = ''

    def summary(self):
        return {'category': self.category, 'final_outcome': self.final_outcome, 'stop': self.stop,
                'attempts': self.attempts, 'correlation_id': self.correlation_id}


class FailureBoundary:
    def __init__(self, budget, *, per_call=30.0, retries=1, backoff=0.1,
                 sleep=asyncio.sleep, wait=asyncio.wait_for, faults=Faults()):
        if (not math.isfinite(per_call) or per_call <= 0 or type(retries) is not int
                or not 0 <= retries <= 5 or not math.isfinite(backoff) or not 0 <= backoff <= 5):
            raise ValueError('Invalid failure boundary limits')
        self.budget, self.per_call, self.retries, self.backoff = budget, per_call, retries, backoff
        self.sleep, self.wait, self.faults = sleep, wait, faults
        self.events = []
        self.messages = json.loads((ROOT/'prompts/hw3/failure_boundary_v1.json').read_text(encoding='utf-8'))

    def reject(self, code):
        category = category_for_code(code)
        correlation = uuid.uuid4().hex
        stop = self.budget.stopped or self.budget.clock() >= self.budget.deadline
        if stop:
            self.budget.stopped = True
        outcome = 'unknown_write' if self.budget.unknown_write else 'terminal'
        self.events.append({'run_id': self.budget.run_id, 'correlation_id': correlation,
                            'event': 'final', 'attempt_count': 0, 'error_category': category,
                            'final_outcome': outcome, 'stop_reason': 'host_policy'})
        return Outcome(category, model_text=self.messages['unknown_write'] if self.budget.unknown_write else self.messages[category],
                       final_outcome=outcome, stop=stop, correlation_id=correlation)

    async def call(self, name, arguments, invoke, *, operation_id=None, write=False):
        arguments = deepcopy(arguments)
        write = write or name == 'save_session_note'
        correlation = uuid.uuid4().hex
        start = self.budget.clock()
        end = min(self.budget.deadline, start+self.per_call)
        used = 0
        uncertain = self.budget.unknown_write

        def emit(event, **fields):
            self.events.append({'run_id': self.budget.run_id, 'correlation_id': correlation,
                                'operation_id': operation_id, 'event': event, **fields})

        def finish(category=None, data=None, reason=None):
            stop = uncertain or self.budget.stopped or reason in {'run_deadline', 'attempt_budget'}
            if stop:
                self.budget.stopped = True
            if uncertain:
                self.budget.unknown_write = True
            outcome = 'unknown_write' if uncertain else ('recovered' if used > 1 else 'succeeded') if category is None else 'terminal'
            text = self.messages['unknown_write'] if uncertain else self.messages[category] if category else ''
            emit('final', attempt_count=used, error_category=category, final_outcome=outcome,
                 stop_reason=reason, elapsed_s=round(self.budget.clock()-start, 6))
            return Outcome(category, data, text, outcome, stop, used, correlation)

        if self.budget.stopped:
            return finish(Category.PERMANENT, reason='run_stopped')
        validator = getattr(self, 'validators', {}).get(name) or (validate_search if name == 'search_adventure' else validate_note)
        if write and (name != 'save_session_note' or not operation_id):
            return finish(Category.DENIED, reason='missing_operation')
        for index in range(1, self.retries+2):
            remaining = end-self.budget.clock()
            if remaining <= 0:
                return finish(Category.TIMEOUT, reason='run_deadline' if self.budget.clock() >= self.budget.deadline else 'call_deadline')
            if self.budget.attempts >= self.budget.max_attempts:
                return finish(Category.TIMEOUT, reason='attempt_budget')
            self.budget.attempts += 1
            used += 1
            attempt_id = uuid.uuid4().hex
            emit('attempt', attempt_id=attempt_id, attempt_count=used, tool=name if name in
                 ('search_adventure', 'get_session_note', 'save_session_note') else 'unknown')
            try:
                validator(name, 'input', arguments)
            except (ValueError, TypeError, KeyError, UnicodeError):
                emit('attempt_result', attempt_id=attempt_id, error_category=Category.INVALID_INPUT)
                return finish(Category.INVALID_INPUT, reason='input_validation')

            dispatched = False
            async def perform():
                nonlocal dispatched
                fault = self.faults.at(index)
                if fault in ('429', '503'):
                    raise TransientFailure(int(fault))
                if fault == 'timeout':
                    await self.sleep(remaining*2)
                    raise TimeoutError()
                dispatched = True
                value = await invoke(remaining, index)
                if fault in ('renamed_field', 'missing_field') and isinstance(value, dict):
                    value = dict(value)
                    removed = value.pop('status', None)
                    if fault == 'renamed_field':
                        value['renamed_status'] = removed
                return value
            try:
                data = await self.wait(perform(), remaining)
                if self.budget.clock() >= end:
                    raise TimeoutError()
            except Exception as error:
                category = category_for_exception(error)
                if write and (category == Category.TIMEOUT or dispatched and category in {Category.TRANSIENT, Category.PERMANENT}):
                    uncertain = True
            else:
                try:
                    validator(name, 'output', data)
                    if data['status'] == 'committed':
                        from hw3.note_authorization import payload_hash
                        if (data['operation_id'] != operation_id or data['campaign'] != arguments['campaign']
                                or data['payload_sha256'] != payload_hash(arguments)):
                            raise ValueError('Unbound receipt')
                    if name == 'get_session_note' and data['status'] == 'ok':
                        if data['campaign'] != arguments['campaign'] or data['note_id'] != arguments['note_id']:
                            raise ValueError('Unbound note')
                except (ValueError, TypeError, KeyError, UnicodeError):
                    category = Category.PERMANENT
                    if write:
                        uncertain = True
                else:
                    if data['status'] == 'error':
                        category = category_for_code(data['error']['code'])
                        if write and category in {Category.TIMEOUT, Category.TRANSIENT}:
                            uncertain = True
                    elif name == 'search_adventure' and not data['results']:
                        category = Category.NO_EVIDENCE
                    else:
                        uncertain = False
                        emit('attempt_result', attempt_id=attempt_id, error_category=None, outcome='validated')
                        return finish(data=data)
            emit('attempt_result', attempt_id=attempt_id, error_category=category,
                 outcome='unknown_write' if uncertain else 'failed')
            if category not in {Category.TIMEOUT, Category.TRANSIENT} or index > self.retries:
                return finish(category, reason='not_transient' if category not in {Category.TIMEOUT, Category.TRANSIENT} else 'retry_limit')
            delay = self.backoff * 2**(index-1)
            if self.budget.clock()+delay >= end or self.budget.attempts >= self.budget.max_attempts:
                return finish(category, reason='attempt_budget' if self.budget.attempts >= self.budget.max_attempts else
                              'run_deadline' if end == self.budget.deadline else 'call_deadline')
            emit('backoff', duration_s=delay, error_category=category)
            await self.sleep(delay)
        raise AssertionError('Unreachable retry state')

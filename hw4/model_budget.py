"""Bind one trusted key to every model attempt made for an HTTP request or worker."""
import asyncio
from collections.abc import Callable
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, replace
from functools import partial
import time

from hw3.model import CostBudgetExceeded
from hw4.observability import emit_span
from hw4.privacy import redact_nested
from hw4.provider import OllamaModel, ProviderCancelled, checked_response, public_provider_error
from hw4.redis_controls import BudgetExceeded, ControlsUnavailable


@dataclass(frozen=True)
class BudgetScope:
    controls: object
    key_id: str
    daily_limit: int
    context_tokens: int


_scope: ContextVar[BudgetScope | None] = ContextVar('hw4_model_budget', default=None)
_call_cancellations: ContextVar[list[Callable[[str], None]] | None] = ContextVar('hw4_call_cancellations', default=None)
_retry = ContextVar('hw4_model_repair', default=False)


@contextmanager
def budget_scope(scope: BudgetScope):
    token = _scope.set(scope)
    try:
        yield
    finally:
        _scope.reset(token)


@contextmanager
def observe_runtime_call(*, is_retry=False):
    """The HW3 wait_for owner can distinguish its own deadline from caller cancellation."""
    pending = []
    token = _call_cancellations.set(pending)
    retry_token = _retry.set(is_retry)
    outcome = 'cancelled'
    try:
        yield
    except TimeoutError:
        outcome = 'model_call_timeout'
        raise
    finally:
        _call_cancellations.reset(token)
        _retry.reset(retry_token)
        for finish_span in pending:
            finish_span(outcome)


def _count(record, field):
    if isinstance(record, dict):
        count = record.get(field)
        if type(count) is int and 0 <= count <= 2**40:
            return count
    return None


async def _finish(task):
    """Join a bounded Redis operation even on a second disconnect/shutdown signal."""
    while not task.done():
        try:
            await asyncio.shield(task)
        except asyncio.CancelledError:
            continue
    return task.result()


async def _settle(controls, reservation, actual):
    operation = asyncio.create_task(controls.settle(reservation, actual))
    try:
        await asyncio.shield(operation)
    except asyncio.CancelledError:
        try:
            await _finish(operation)
        except ControlsUnavailable:
            pass  # An unacknowledged settlement cannot free extra allowance.
        raise


class BudgetedModel:
    """Gateway model shared by all turns; quota state belongs to the current caller."""

    def __init__(self, model, *, secrets=()):
        self.model = model
        self._secrets = tuple(secrets)
        self.active = 0
        identity = getattr(model, 'identity', None)
        self._provider = 'ollama' if isinstance(model, OllamaModel) else 'unknown'
        if isinstance(identity, dict) and identity.get('provider') == 'openai':
            self._provider = 'openai'

    @property
    def identity(self):
        return redact_nested(self.model.identity, self._secrets)

    async def achat(self, call):
        scope = _scope.get()
        if scope is None:
            raise ControlsUnavailable()
        # Ollama bounds the entire rendered input (system/template, tools, history,
        # user, feedback, schema) by num_ctx. num_predict is an independent hard cap.
        # Reserve that bound without guessing the tokenizer or the template expansion.
        num_ctx = getattr(getattr(self.model, 'options', None), 'context', scope.context_tokens)
        if (type(num_ctx) is not int or num_ctx <= 0 or type(call.max_output) is not int
                or not 1 <= call.max_output <= 4096):
            raise ControlsUnavailable()
        # Adapters that read ModelCall.context must see the limit we reserve, too.
        provider_call = replace(call, context=num_ctx,
                                messages=redact_nested(call.messages, self._secrets),
                                tools=redact_nested(call.tools, self._secrets, schema=True),
                                response_schema=redact_nested(call.response_schema, self._secrets, schema=True))
        reserve = asyncio.create_task(scope.controls.reserve(scope.key_id, num_ctx + call.max_output,
                                                             scope.daily_limit))
        try:
            reservation = await asyncio.shield(reserve)
        except asyncio.CancelledError:
            # This reservation may already have landed. No provider call was sent.
            try:
                reservation = await _finish(reserve)
                await _finish(asyncio.create_task(scope.controls.settle(reservation, 0)))
            except (BudgetExceeded, ControlsUnavailable):
                pass
            raise

        started = time.perf_counter()
        provider_elapsed = None
        first_content_ms = None
        prompt = completion = status = None
        outcome = 'cancelled'
        safe_error = None
        self.active += 1
        try:
            raw = await self.model.achat(provider_call)
            provider_elapsed = time.perf_counter() - started
            prompt, completion = _count(raw, 'prompt_eval_count'), _count(raw, 'eval_count')
            safe = checked_response(raw, self._secrets, provider_elapsed)
            status = safe.get('_transport', {}).get('status')
            first = safe.get('_transport', {}).get('first_content_s')
            if first is not None:
                first_content_ms = round(1000*first, 3)
            outcome = 'ok'
        except ProviderCancelled as cancelled:
            status = cancelled.status
            prompt = _count(cancelled.usage, 'input_tokens')
            completion = _count(cancelled.usage, 'output_tokens')
            raise
        except CostBudgetExceeded:
            # The HW3 dollar ledger denies before dispatch to the provider.
            safe_error = CostBudgetExceeded('cost_budget')
            outcome = 'cost_budget'
        except Exception as error:
            safe_error = public_provider_error(error, time.perf_counter() - started)
            outcome = safe_error.kind
            status = safe_error.signal['status']
            if prompt is None:
                prompt = safe_error.signal['input_tokens']
            if completion is None:
                completion = safe_error.signal['output_tokens']
        finally:
            self.active -= 1
            if provider_elapsed is None:
                provider_elapsed = time.perf_counter() - started
            if outcome not in ('cost_budget', 'capacity_exhausted'):
                finish_span = partial(emit_span, 'model', duration_ms=provider_elapsed * 1000,
                                      provider=self._provider, input_tokens=prompt, output_tokens=completion,
                                      provider_status=status, is_retry=_retry.get(),
                                      provider_first_content_ms=first_content_ms)
                deferred = _call_cancellations.get()
                if outcome == 'cancelled' and deferred is not None:
                    deferred.append(finish_span)
                else:
                    finish_span(outcome)
            actual = prompt + completion if prompt is not None and completion is not None else None
            if outcome in ('cost_budget', 'capacity_exhausted'):
                actual = 0
            settlement = 'settlement_unknown'
            settled_at = time.perf_counter()
            try:
                await _settle(scope.controls, reservation, actual)
                settlement = 'settled' if actual is not None else 'reservation_retained'
            except ControlsUnavailable:
                # The existing hold covers uncertain settlement. Fail closed on
                # a successful generation; preserve a known upstream failure.
                if outcome == 'ok':
                    raise
            finally:
                charged = reservation.amount if settlement == 'reservation_retained' else (
                    actual if settlement == 'settled' else None)
                emit_span('budget', settlement, (time.perf_counter()-settled_at)*1000,
                          reserved_tokens=reservation.amount, charged_tokens=charged)
        # A traceback exporter cannot walk into the provider's original exception.
        if safe_error is not None:
            raise safe_error
        return safe


"""Bounded, metadata-only observations for one HW4 process."""
from collections import Counter, defaultdict, deque
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass, field
import json
import logging
from logging.handlers import RotatingFileHandler
import math
from pathlib import Path
import re
from threading import Lock
import time
from uuid import uuid4

from hw4.audit import _SpanLine


_routes = set('ask stream chat job_submit job_status job_worker approvals confirm cancel health metrics other'.split())
_markers = {'first_event', 'first_model_content_token', 'first_answer_text'}
_stages = _markers | set('gateway input_guardrail output_guardrail search query_embedding retrieval rerank '
                         'model tool fallback job queue search_queue cache budget tool_attempt public_format_hint'.split())
_outcomes = set('''
    ok error unknown answer abstain denied clarify pending_approval failed success succeeded accepted queued running interrupted
    validated no_evidence blocked read_only input_masked cancelled request_cancelled invalid_request
    invalid_credentials scope_denied capacity_exhausted provider_timeout model_call_timeout provider_429 provider_5xx
    provider_transport provider_protocol provider_error runtime_deadline cost_budget approval_denied approval_conflict
    approval_expired approval_unavailable output_rejected internal_error not_found method_not_allowed rate_limited
    daily_token_limit controls_unavailable notebook_unavailable untrusted_input untrusted_retrieval insufficient_evidence worker_interrupted
    owner_unavailable invalid_brief invalid_model_output runtime_stopped queue_full masked passed cache_hit unavailable unknown_write
    cache_miss cache_bypass settled reservation_retained settlement_unknown
'''.split())
_tools = {'search_adventure', 'get_session_note', 'save_session_note'}
_gauges = {'requests', 'jobs', 'requests_capacity', 'jobs_capacity', 'search_active', 'search_capacity',
           'model_active', 'model_capacity', 'session_count', 'session_capacity', 'queue_depth', 'queue_limit',
           'quota_used', 'quota_limit', 'budget_used', 'budget_limit'}
_guard_blocks = {'untrusted_input', 'untrusted_retrieval', 'output_rejected', 'read_only', 'blocked'}
_upstream_alerts = {'provider_timeout', 'provider_5xx'}
_provider_errors = _upstream_alerts | {'provider_429', 'provider_transport', 'provider_protocol'}
_application_stops = {'runtime_deadline', 'model_call_timeout', 'cost_budget', 'daily_token_limit'}
_local_rate = 'ollama-local-external-charge-v1'
_latency_stages = _markers | {'gateway', 'queue', 'job'}
_sample_limit = 512
_context = ContextVar('hw4_observation_context', default=None)

# The private logger has a single JSON-line formatter and never takes caller dictionaries or exceptions.
_logger = logging.getLogger('hw4.spans')
_logger.propagate = False
if not _logger.handlers:
    _logger.addHandler(logging.StreamHandler())
_logger.setLevel(logging.INFO)


def _label(value, allowed, default='unknown'):
    return value if type(value) is str and value in allowed else default


def _number(value):
    return type(value) in (float, int) and 0 <= value <= 1e15 and math.isfinite(value)


def _tokens(value):
    return value if type(value) is int and 0 <= value <= 2**40 else None


def _status(value):
    return value if type(value) is int and 100 <= value <= 599 else None


def _quantiles(values):
    ordered = sorted(values)

    def nearest(fraction):
        return ordered[math.ceil(len(ordered) * fraction) - 1] if ordered else None

    return {'samples': len(ordered), 'p50_ms': nearest(0.5), 'p95_ms': nearest(0.95)}


@dataclass
class _Request:
    owner: 'Observability'
    trace_id: str
    route: str
    start: float
    outcome: str | None = None
    marks: set = field(default_factory=set)
    guard_blocked: bool = False


class _InboxFile(RotatingFileHandler):
    def handleError(self, record):
        # A failed write must be visible in metrics and must not start the cooldown.
        raise


def set_outcome(outcome):
    request = _context.get()
    if request is not None:
        request.outcome = _label(outcome, _outcomes)


def current_outcome(default=None):
    request = _context.get()
    return request.outcome if request is not None and request.outcome is not None else default


def current_trace_id():
    request = _context.get()
    return request.trace_id if request is not None else None


def mark(name):
    request = _context.get()
    if request is None or name not in _markers:
        return
    with request.owner.lock:
        if name in request.marks:
            return
        request.marks.add(name)
    emit_span(name, 'ok', (request.owner.clock() - request.start) * 1000)


def emit_span(stage, outcome, duration_ms, *, provider=None, provider_status=None, http_status=None,
              input_tokens=None, output_tokens=None, tool=None, is_retry=False, charged_tokens=None,
              reserved_tokens=None, items=None, onnx_calls=None, provider_first_content_ms=None):
    """Discard unknown stages and labels. No free-form attribute/export or exception API."""
    request = _context.get()
    if request is None or type(stage) is not str or stage not in _stages:
        return
    obs = request.owner
    span = {'trace_id': request.trace_id, 'span_id': uuid4().hex, 'route': request.route, 'stage': stage,
            'outcome': _label(outcome, _outcomes), 'unix_time': round(obs.wall_clock(), 3),
            'duration_ms': round(duration_ms, 3) if _number(duration_ms) else None}
    if stage == 'model':
        source = _label(provider, {'ollama', 'openai'})
        span.update(provider=source, provider_status=_status(provider_status), is_retry=is_retry is True,
                    provider_first_content_ms=provider_first_content_ms if _number(provider_first_content_ms) else None,
                    input_tokens=_tokens(input_tokens), output_tokens=_tokens(output_tokens),
                    estimated_external_usd=0.0 if source == 'ollama' else None,
                    rate_version=_local_rate if source == 'ollama' else 'unavailable')
        status = span['provider_status']
        if ((span['outcome'] == 'provider_5xx' and (status is None or status < 500)) or
                (span['outcome'] == 'provider_429' and status != 429)):
            span['outcome'] = 'provider_transport'
    elif stage == 'budget':
        span.update(reserved_tokens=_tokens(reserved_tokens), charged_tokens=_tokens(charged_tokens))
    elif stage in ('query_embedding', 'rerank') and onnx_calls is not None:
        span.update(input_tokens=_tokens(input_tokens), items=_tokens(items), onnx_calls=_tokens(onnx_calls))
    elif stage in ('tool','tool_attempt'):
        span['tool'] = _label(tool, _tools)
        if stage == 'tool_attempt':
            span['is_retry'] = is_retry is True
    elif stage == 'gateway':
        span['http_status'] = _status(http_status)
    obs._record(span)


class Observability:
    def __init__(self, state_dir, *, clock=time.perf_counter, wall_clock=time.time):
        self.clock = clock
        self.wall_clock = wall_clock
        self.lock = Lock()
        self.inbox = Path(state_dir) / 'observability' / 'ops-inbox.jsonl'
        self.inbox.parent.mkdir(parents=True, exist_ok=True)
        self._spans = deque(maxlen=4096)
        self._latencies = defaultdict(lambda: deque(maxlen=_sample_limit))
        self._traffic = defaultdict(Counter)
        self._jobs = Counter()
        self._errors = Counter()
        self._gauges = {'requests': 0, 'jobs': 0}
        self._usage = Counter()
        self._evidence = Counter()
        self._recent_faults = deque(maxlen=3)
        self._last_fire = -math.inf
        self._firing = False
        self._inbox_errors = 0

    @contextmanager
    def bind(self, trace_id, route):
        if not isinstance(trace_id, str) or not re.fullmatch('[0-9a-f]{32}', trace_id):
            raise ValueError('invalid_trace_id')
        token = _context.set(_Request(self, trace_id, _label(route, _routes, 'other'), self.clock()))
        try:
            yield
        finally:
            _context.reset(token)

    def gauge(self, name, value):
        if name in _gauges and (_number(value) or value is None):
            with self.lock:
                self._gauges[name] = value

    def active(self, name, delta):
        if name in _gauges and type(delta) is int:
            with self.lock:
                self._gauges[name] = max(0, (self._gauges.get(name) or 0) + delta)

    def trace(self, trace_id):
        with self.lock:
            return [dict(s) for s in self._spans if s['trace_id'] == trace_id]

    def _alert(self, span):
        now = self.clock()
        if span['outcome'] in _upstream_alerts:
            self._recent_faults.append((now, span['trace_id']))
            enough = len(self._recent_faults) == 3 and now - self._recent_faults[0][0] <= 60
            if self._firing or now - self._last_fire < 300 or not enough:
                return
            event = 'firing'
            traces = [trace for _, trace in self._recent_faults]
        elif (span['outcome'] == 'ok' and self._firing and self._recent_faults
              and now - self._recent_faults[-1][0] >= 60):
            event = 'recovered'
            traces = [self._recent_faults[-1][1], span['trace_id']]
        else:
            return
        record = {'event': event, 'alert': 'upstream_unavailable', 'recipient': 'service_owner_on_call',
                  'unix_time': span['unix_time'], 'trace_ids': traces,
                  'symptom': 'three upstream timeout or 5xx failures within 60 seconds',
                  'first_action': 'Inspect provider readiness and worker/queue load.'}
        try:
            # Alerts are rare and append under the single-process metrics lock. Rotate at 256 KiB.
            handler = _InboxFile(self.inbox, maxBytes=256 * 1024, backupCount=2, encoding='utf-8')
            try:
                message = json.dumps(record, separators=(',', ':'))
                handler.emit(logging.LogRecord('hw4.oncall', logging.WARNING, '', 0, message, (), None))
            finally:
                handler.close()
        except OSError:
            self._inbox_errors += 1
            return
        self._firing = event == 'firing'
        if self._firing:
            self._last_fire = now
        else:
            self._recent_faults.clear()

    def _record(self, span):
        _logger.info(_SpanLine(json.dumps(span, separators=(',', ':'), allow_nan=False)))
        stage, outcome, route = span['stage'], span['outcome'], span['route']
        with self.lock:
            self._spans.append(span)
            if stage in _latency_stages and span['duration_ms'] is not None:
                self._latencies[stage, route].append(span['duration_ms'])
            if stage == 'gateway':
                self._traffic[route][outcome] += 1
                if outcome in {'rate_limited', 'daily_token_limit', 'cost_budget'}:
                    self._errors['gateway_429'] += 1
            elif stage == 'job':
                self._jobs[outcome] += 1
            elif stage == 'model':
                self._usage['model_calls'] += 1
                for key in ('input_tokens', 'output_tokens'):
                    if span[key] is None:
                        self._usage[key + '_unknown_calls'] += 1
                    else:
                        self._usage[key + '_measured'] += span[key]
                if span['estimated_external_usd'] is None:
                    self._usage['external_cost_unknown_calls'] += 1
                if outcome in _provider_errors:
                    self._errors[outcome] += 1
                self._alert(span)
            if stage in {'gateway', 'job'} and outcome in _application_stops:
                self._errors[outcome] += 1
            if stage in {'input_guardrail', 'output_guardrail', 'search'} and outcome in _guard_blocks:
                request = _context.get()
                if not request.guard_blocked:
                    self._errors['guardrail_blocks'] += 1
                    request.guard_blocked = True
            if stage == 'output_guardrail' and outcome in {'no_evidence', 'validated'}:
                self._evidence[outcome] += 1

    def snapshot(self):
        with self.lock:
            denominator = self._evidence.total()
            numerator = self._evidence['no_evidence']
            usage_keys = ('model_calls', 'input_tokens_measured', 'output_tokens_measured',
                          'input_tokens_unknown_calls', 'output_tokens_unknown_calls', 'external_cost_unknown_calls')
            usage = {key: self._usage[key] for key in usage_keys}
            usage.update(known_external_usd=0.0, rate_version=_local_rate, infrastructure_usd=None)
            usage['estimated_external_usd'] = None if usage['external_cost_unknown_calls'] else 0.0
            latency = {stage: {} for stage in sorted(_latency_stages)}
            for (stage, route), values in self._latencies.items():
                latency[stage][route] = _quantiles(values)
            return {'latency': latency, 'sample_limit_per_stage_route': _sample_limit,
                    'traffic': {'requests': {r: dict(counts) for r, counts in self._traffic.items()},
                                'jobs': dict(self._jobs)},
                    'errors': {k: self._errors[k] for k in sorted(
                        _provider_errors | _application_stops | {'gateway_429', 'guardrail_blocks'})},
                    'no_evidence': {'numerator': numerator, 'denominator': denominator,
                                    'fraction': numerator / denominator if denominator else None},
                    'saturation': dict(self._gauges), 'usage': usage,
                    'alert': {'firing': self._firing, 'inbox_write_failures': self._inbox_errors}}

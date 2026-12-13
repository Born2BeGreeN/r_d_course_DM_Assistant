"""Reconcile independently measured client observations and the isolated gateway's JSON spans."""
import argparse
from collections import Counter, defaultdict
from datetime import date
from decimal import Decimal
import hashlib
import json
import math
import os
from pathlib import Path
import re
from tempfile import NamedTemporaryFile
from typing import get_args
from urllib.parse import urlsplit

from hw4.http_contracts import ErrorCode
from hw4.observability import _outcomes, _stages, _tools


QUANTILES = 'Nearest rank over recorded durations in ms: sorted[ceil(p*n)-1]. Nulls excluded and counted.'
QID = re.compile(r'q[0-9]{2,3}')
TRACE = re.compile(r'[0-9a-f]{32}')
PHASES = {'cold', 'warm', 'stress'}
STATUSES = {'answer', 'abstain', 'clarify', 'denied', 'pending_approval', 'error'}
ERRORS = set(get_args(ErrorCode)) | {'client_timeout', 'client_transport', 'client_protocol', 'http_error'}
MODEL_ID = re.compile(r'[A-Za-z0-9][A-Za-z0-9.:/_-]{0,120}')


def number(value):
    return value if type(value) in (int, float) and math.isfinite(value) and value >= 0 else None


def count(value):
    return value if type(value) is int and 0 <= value <= 2**53 else None


def http_status(value):
    return value if type(value) is int and 100 <= value <= 599 else None


def label(value, allowed):
    return value if type(value) is str and value in allowed else 'unknown'


def identifier(value, pattern):
    return value if isinstance(value, str) and pattern.fullmatch(value) else None


def client_row(row):
    if not isinstance(row, dict):
        raise ValueError('invalid_benchmark_client_record')
    phase = row.get('phase')
    round_id = count(row.get('round'))
    qid = identifier(row.get('query_id'), QID)
    if (phase not in PHASES or round_id is None or qid is None or
            row.get('request_id') != f'{phase}-{round_id:02d}-{qid}' or row.get('route') not in {'sse', 'json'}):
        raise ValueError('invalid_benchmark_schedule_position')
    status = label(row.get('status'), STATUSES)
    terminal = label(row.get('terminal'), {'result', 'error', 'incomplete'})
    requested_sse = row['route'] == 'sse'
    ttft = number(row.get('ttft_ms')) if requested_sse and terminal == 'result' and status != 'error' else None
    return {'request_id': row['request_id'], 'query_id': qid, 'route': row['route'], 'phase': phase, 'round': round_id,
            'wave': count(row.get('wave')), 'client': count(row.get('client')),
            'trace_id': identifier(row.get('trace_id'), TRACE), 'status': status, 'terminal': terminal,
            'error': label(row['error'], ERRORS) if row.get('error') is not None else None,
            'http_status': http_status(row.get('http_status')), 'terminal_http_status': http_status(row.get('terminal_http_status')),
            'e2e_ms': number(row.get('e2e_ms')), 'terminal_ms': number(row.get('terminal_ms')), 'ttft_ms': ttft,
            'first_event_ms': number(row.get('first_event_ms')) if requested_sse else None,
            'provider_content_event_ms': number(row.get('provider_content_event_ms')) if requested_sse else None,
            'client_attempts': count(row.get('client_attempts')), 'timed_out': row.get('timed_out') is True,
            'source_count': count(row.get('source_count'))}


def safe_spans(raw):
    """Only dedicated benchmark ask/stream traffic. Count a span ID exactly once across log copies."""
    traces = defaultdict(list)
    seen = set()
    duplicates = 0
    for row in raw:
        if not isinstance(row, dict) or row.get('route') not in ('ask', 'stream'):
            continue
        trace, sid = identifier(row.get('trace_id'), TRACE), identifier(row.get('span_id'), TRACE)
        if not trace or not sid or row.get('stage') not in _stages:
            raise ValueError('invalid_benchmark_span_identity')
        if sid in seen:
            duplicates += 1
            continue
        seen.add(sid)
        stage = row['stage']
        span = {'span_id': sid, 'stage': stage, 'outcome': label(row.get('outcome'), _outcomes),
                'duration_ms': number(row.get('duration_ms'))}
        if stage == 'model':
            span.update(provider=label(row.get('provider'), {'ollama', 'openai'}), provider_status=http_status(row.get('provider_status')),
                        input_tokens=count(row.get('input_tokens')), output_tokens=count(row.get('output_tokens')),
                        is_retry=row.get('is_retry') is True, provider_first_content_ms=number(row.get('provider_first_content_ms')))
        elif stage in ('tool', 'tool_attempt'):
            span['tool'] = label(row.get('tool'), _tools)
            if stage == 'tool_attempt':
                span['is_retry'] = row.get('is_retry') is True
        elif stage in ('query_embedding', 'rerank'):
            span.update(items=count(row.get('items')), onnx_calls=count(row.get('onnx_calls')),
                        input_tokens=count(row.get('input_tokens')))
        elif stage == 'budget':
            span.update(reserved_tokens=count(row.get('reserved_tokens')), charged_tokens=count(row.get('charged_tokens')))
        elif stage == 'gateway':
            span['http_status'] = http_status(row.get('http_status'))
        traces[trace].append(span)
    return traces, duplicates


def distribution(values, population='requests'):
    values = list(values)
    sample = sorted(v for v in values if v is not None)

    def percentile(p):
        return sample[math.ceil(p * len(sample)) - 1] if sample else None

    return {'eligible_' + population: len(values), 'measured': len(sample), 'na': len(values)-len(sample),
            'p50_ms': percentile(.50), 'p99_ms': percentile(.99)}


def timing_rows(rows):
    return {k: distribution(r[k] for r in rows) for k in ('e2e_ms', 'ttft_ms')}


def usage(spans):
    models = [s for s in spans if s['stage'] == 'model']
    result = {'model_attempts': len(models)}
    for field in ('input_tokens', 'output_tokens'):
        values = [s[field] for s in models]
        result[field + '_measured'] = sum(v for v in values if v is not None)
        result[field + '_unknown_calls'] = values.count(None)
    budget = [s for s in spans if s['stage'] == 'budget']
    result.update(budget_decisions=len(budget),
                  reserved_tokens_known=sum(s['reserved_tokens'] for s in budget if s['reserved_tokens'] is not None),
                  retained_tokens_known=sum(s['charged_tokens'] for s in budget
                                            if s['outcome'] == 'reservation_retained' and s['charged_tokens'] is not None),
                  retained_reservations=sum(s['outcome'] == 'reservation_retained' for s in budget),
                  unacknowledged_settlements=sum(s['outcome'] == 'settlement_unknown' for s in budget))
    return result


def reconcile(request, spans):
    groups = defaultdict(list)
    for span in spans:
        groups[span['stage']].append(span)
    complete = len(groups['gateway']) == 1
    cache = next((s['outcome'] for s in groups['cache']), None)
    if not cache:
        cache = 'not_reached' if complete and not groups['model'] and request['status'] == 'error' else 'unknown'
    marker = groups['first_model_content_token']
    request.update(trace_coverage='gateway_seen' if complete else ('partial' if spans else 'unmatched'),
                   cache=cache, gateway_to_first_model_content_ms=marker[0]['duration_ms'] if marker else None,
                   observed_attempts={'client': request['client_attempts'], 'model': len(groups['model']),
                                      'model_retry': sum(s['is_retry'] for s in groups['model']), 'tool': len(groups['tool_attempt']),
                                      'tool_dispatched': len(groups['tool']), 'tool_retry': sum(s['is_retry'] for s in groups['tool_attempt']),
                                      'fallback': len(groups['fallback'])},
                   model_outcomes=dict(Counter(s['outcome'] for s in groups['model'])),
                   tools=dict(Counter(s['tool'] for s in groups['tool'])),
                   stage_observations=spans, usage=usage(spans))
    if not spans:
        # An absent server trace cannot establish zero model/tool attempts or zero usage.
        for field in request['observed_attempts']:
            if field != 'client':
                request['observed_attempts'][field] = None
        request['usage'] = None
    return request


def phase_report(rows):
    sse = [r for r in rows if r['route'] == 'sse']
    failed = [r for r in rows if r['terminal'] != 'result' or r['status'] == 'error']
    return {'attempted': len(rows), 'distinct_questions': len({r['query_id'] for r in rows}),
            'statuses': dict(Counter(r['status'] for r in rows)), 'errors': dict(Counter(r['error'] or 'unknown' for r in failed)),
            'timeouts': sum(r['timed_out'] for r in rows), 'cache': dict(Counter(r['cache'] for r in rows)),
            'attempt_counts_observed': {k: sum(r['observed_attempts'][k] or 0 for r in rows)
                                        for k in ('client', 'model', 'model_retry', 'tool', 'tool_dispatched', 'tool_retry', 'fallback')},
            'trace_coverage': dict(Counter(r['trace_coverage'] for r in rows)),
            'latency': {**timing_rows(rows), 'failed_e2e_ms': distribution(r['e2e_ms'] for r in failed),
                        'sse_ttft_ms': distribution(r['ttft_ms'] for r in sse),
                        'sse_factual_answer_ttft_ms': distribution(r['ttft_ms'] for r in sse if r['status'] == 'answer'),
                        'sse_first_event_ms': distribution(r['first_event_ms'] for r in sse),
                        'gateway_to_first_model_content_ms': distribution(r['gateway_to_first_model_content_ms'] for r in rows),
                        'provider_call_first_content_ms': distribution(
                            (s['provider_first_content_ms'] for r in rows for s in r['stage_observations'] if s['stage'] == 'model'),
                            'model_attempts')},
            'by_route': {route: timing_rows([r for r in rows if r['route'] == route]) for route in ('sse', 'json')},
            'by_status': {status: timing_rows([r for r in rows if r['status'] == status])
                          for status in sorted({r['status'] for r in rows})}}


def tariffs_for(manifest):
    tariffs = {}
    for row in manifest.get('tariffs', []):
        model = identifier(row.get('model_id'), MODEL_ID)
        url = urlsplit(row['source_url'])
        if (not model or model in tariffs or row.get('currency') != 'USD' or url.scheme != 'https'
                or url.hostname not in {'openai.com', 'platform.openai.com', 'developers.openai.com'}
                or url.username or url.password or url.query or url.fragment):
            raise ValueError('invalid_benchmark_tariff')
        tariff = {'model_id': model, 'currency': 'USD', 'source_url': url.geturl(),
                  'verified_date': date.fromisoformat(row['verified_date']).isoformat()}
        for key in ('input_per_million', 'cached_input_per_million', 'output_per_million'):
            value = row.get(key)
            if not isinstance(value, str) or not re.fullmatch(r'[0-9]{1,5}(?:\.[0-9]{1,6})?', value):
                raise ValueError('invalid_benchmark_price')
            tariff[key] = value
        tariffs[model] = tariff
    return tariffs


def billing_rows(rows, tariffs, reservations):
    """Match the append-only reservation and settlement journals by this run's actual call IDs."""
    by_trace = defaultdict(list)
    holds = {}
    finished = {}
    for row in reservations:
        cid = identifier(row.get('call_id'), TRACE)
        trace, model = identifier(row.get('trace_id'), TRACE), identifier(row.get('model_id'), MODEL_ID)
        ceiling = count(row.get('reserved_nano_usd'))
        if not cid or not trace or model not in tariffs or ceiling is None:
            raise ValueError('invalid_benchmark_reservation')
        if cid in holds and holds[cid] != (trace, model, ceiling):
            raise ValueError('conflicting_benchmark_reservation')
        holds[cid] = (trace, model, ceiling)
    for row in rows:
        cid = identifier(row.get('call_id'), TRACE)
        trace, model = identifier(row.get('trace_id'), TRACE), identifier(row.get('model_id'), MODEL_ID)
        if not cid or not trace or model not in tariffs or row.get('component') != 'model':
            raise ValueError('invalid_benchmark_billing_metadata')
        call = {key: count(row.get(key)) for key in ('input_tokens', 'cached_input_tokens', 'output_tokens',
                                                      'charge_nano_usd', 'reserved_nano_usd', 'retained_nano_usd')}
        if holds.get(cid) != (trace, model, call['reserved_nano_usd']):
            raise ValueError('unmatched_benchmark_settlement')
        call['model_id'] = model
        call['settlement_recorded'] = True
        call['dispatched'] = row.get('dispatched', True)
        if type(call['dispatched']) is not bool:
            raise ValueError('invalid_dispatch_flag')
        total, cached, output = (call[key] for key in ('input_tokens', 'cached_input_tokens', 'output_tokens'))
        if cached is not None and total is not None and cached > total:
            raise ValueError('invalid_cached_input_usage')
        tariff = tariffs[model]
        known = Decimal(0)
        if cached is not None:
            known += cached * Decimal(tariff['cached_input_per_million'])
            if total is not None:
                known += (total - cached) * Decimal(tariff['input_per_million'])
        if output is not None:
            known += output * Decimal(tariff['output_per_million'])
        call['known_subtotal_nano_usd'] = int(known * 1000)
        if call['charge_nano_usd'] is not None:
            if call['dispatched'] and None in (total, cached, output):
                raise ValueError('charge_without_measured_usage')
            # Nondispatch is a known zero. Measured usage is charged only once in each tariff band.
            if Decimal(call['charge_nano_usd']) != known * 1000 or (not call['dispatched'] and known):
                raise ValueError('measured_charge_does_not_match_dated_tariff')
        if cid in finished:
            if finished[cid] != call:
                raise ValueError('conflicting_benchmark_settlement')
            continue
        finished[cid] = call
        by_trace[trace].append(call)
    for cid in holds.keys() - finished.keys():
        trace, model, ceiling = holds[cid]
        by_trace[trace].append({'model_id': model, 'input_tokens': None, 'output_tokens': None, 'cached_input_tokens': None,
                                'charge_nano_usd': None, 'reserved_nano_usd': ceiling, 'retained_nano_usd': None,
                                'settlement_recorded': False, 'dispatched': None, 'known_subtotal_nano_usd': 0})
    return by_trace


def dollars(nanodollars):
    return float(Decimal(nanodollars)/1_000_000_000)


def external_charge(traces, requests, manifest, by_trace, tariffs):
    sample_size = len(requests)
    spans = [s for group in traces.values() for s in group]
    paid = manifest.get('mode') == 'paid'
    local = manifest.get('mode') == 'local'
    expected_provider = 'openai' if paid else 'ollama'
    unknown = (not (local or paid) or any(s['stage'] == 'model' and s['provider'] != expected_provider for s in spans))
    calls = [call for group in by_trace.values() for call in group]
    unknown_charges = sum(call['charge_nano_usd'] is None for call in calls)
    missing = 0
    extra = 0
    if paid:
        for tid in traces.keys() | by_trace.keys():
            actual = sum(s['stage'] == 'model' for s in traces.get(tid, []))
            tied = by_trace.get(tid, [])
            missing += max(actual - len(tied), 0)
            extra += max(sum(c['dispatched'] is True for c in tied) - actual, 0)
        # Incomplete/crashed runs may have outstanding durable holds not yet present in the settled journal.
        unknown |= bool(unknown_charges or missing or extra or not tariffs or manifest.get('status') != 'COMPLETE' or
                        any(r['trace_coverage'] != 'gateway_seen' for r in requests))
    elif calls:
        raise ValueError('unexpected_billing_in_local_run')
    known_charge = sum(call['known_subtotal_nano_usd'] for call in calls)
    costs = {}
    for stage in ('model', 'query_embedding', 'retrieval', 'rerank', 'tool', 'fallback'):
        items = [s for s in spans if s['stage'] == stage]
        costs[stage] = {'executions_observed': len(items), 'duration_ms_observed': sum(s['duration_ms'] for s in items
                                                                                    if s['duration_ms'] is not None),
                        'external_usd': (None if unknown else dollars(known_charge)) if stage == 'model' else 0}
    measured = usage(spans)
    costs['model'].update(model_id=identifier(manifest.get('model_id'), MODEL_ID), input_tokens_measured=measured['input_tokens_measured'],
                          output_tokens_measured=measured['output_tokens_measured'],
                          input_tokens_unknown_calls=measured['input_tokens_unknown_calls'],
                          output_tokens_unknown_calls=measured['output_tokens_unknown_calls'])
    if paid:
        # A late usage frame can be recorded by the paid adapter even when the caller disconnects.
        # The billing journal is authoritative; reserved but unacknowledged calls remain unknown.
        billable = [c for c in calls if c['dispatched'] is not False]
        for field in ('input_tokens', 'cached_input_tokens', 'output_tokens'):
            costs['model'][field+'_measured'] = sum(c[field] for c in billable if c[field] is not None)
            costs['model'][field+'_unknown_calls'] = missing + sum(c[field] is None for c in billable)
    for stage in ('query_embedding', 'rerank'):
        items = [s for s in spans if s['stage'] == stage]
        for key in ('input_tokens', 'items', 'onnx_calls'):
            costs[stage][key + '_measured'] = sum(s[key] for s in items if s[key] is not None)
            costs[stage][key + '_unknown_stages'] = sum(s[key] is None for s in items)
        costs[stage]['model_id'] = ('intfloat/multilingual-e5-small' if stage == 'query_embedding'
                                    else 'cross-encoder/mmarco-mMiniLMv2-L12-H384-v1')
    normalization = None if unknown or not sample_size else dollars(known_charge)*1000/sample_size
    return {'currency': 'USD', 'attempted_client_requests': sample_size, 'usage': measured,
            'serving_components': costs, 'serving_external_usd_known_subtotal': dollars(known_charge),
            'serving_external_usd_total': None if unknown else dollars(known_charge),
            'serving_external_usd_per_1000': normalization,
            'formula': '1000 * total serving provider charge in USD / all attempted client requests',
            'infra_cost_usd': None, 'rate_version': 'ollama-local-external-charge-v1' if local else 'dated_standard_tariff',
            'paid_billing_calls': len(calls), 'paid_unknown_charges': unknown_charges, 'model_attempts_missing_bill': missing,
            'known_before_dispatch_cancellations': sum(c['dispatched'] is False for c in calls),
            'bills_without_model_span': extra, 'paid_retained_nano_usd_known': sum(call['retained_nano_usd'] or 0 for call in calls),
            'unacknowledged_paid_reservation_ceiling_nano_usd': sum(call['reserved_nano_usd'] for call in calls
                                                                    if not call['settlement_recorded']),
            'paid_tariffs': list(tariffs.values()), 'evaluation_only_judge': {'executions': 0, 'external_usd': 0}}


def aggregate(requests, span_rows, manifest, workload, billing=(), reservations=(), receipt_links=()):
    traces, duplicates = safe_spans(span_rows)
    tariffs = tariffs_for(manifest)
    by_trace = billing_rows(billing, tariffs, reservations)
    requests = [client_row(r) for r in requests]
    request_ids = {r['request_id'] for r in requests}
    if len(request_ids) != len(requests):
        raise ValueError('duplicate_client_request_id')
    links = {}
    for entry in receipt_links:
        qid, tid = entry['request_id'], identifier(entry['trace_id'], TRACE)
        if not tid or not re.fullmatch(r'(cold|warm|stress)-[0-9]{2}-q[0-9]{2,3}', qid) or qid in links:
            raise ValueError('invalid_benchmark_receipt_link')
        links[qid] = tid
    if len(set(links.values())) != len(links):
        raise ValueError('reused_server_trace')
    for r in requests:
        linked = links.get(r['request_id'])
        if linked and r['trace_id'] and r['trace_id'] != linked:
            raise ValueError('conflicting_server_trace')
        r['trace_id_source'] = 'response' if r['trace_id'] else ('server_receipt' if linked else 'unavailable')
        r['trace_id'] = r['trace_id'] or linked
    ids = [r['trace_id'] for r in requests if r['trace_id'] is not None]
    if len(set(ids)) != len(ids):
        raise ValueError('duplicate_client_trace_id')
    for r in requests:
        reconcile(r, traces.get(r['trace_id'], []))
        r['paid_billing'] = by_trace.get(r['trace_id'], [])
    orphan = sorted(set(traces) - set(ids))
    planned = set()
    rounds = workload['warm_rounds']
    questions = {q['id'] for q in workload['questions']}
    planned.add(f"cold-00-{workload['cold_query_id']}")
    for qid in questions:
        planned.add(f'stress-00-{qid}')
        for i in range(1, rounds+1):
            planned.add(f'warm-{i:02d}-{qid}')
    groups = {p: phase_report([r for r in requests if r['phase'] == p]) for p in ('cold', 'warm', 'stress')}
    groups['warm_rounds'] = {str(i): phase_report([r for r in requests if r['phase'] == 'warm' and r['round'] == i])
                             for i in range(1, rounds+1)}
    complete = request_ids == planned and len(questions) >= 20 and rounds >= 3
    groups['all'] = phase_report(requests)
    stages = defaultdict(list)
    for trace in traces.values():
        for span in trace:
            stages[span['stage']].append(span['duration_ms'])
    example = next((r for r in requests if r['status'] == 'answer' and r['tools'] and r['trace_coverage'] == 'gateway_seen'),
                   next((r for r in requests if r['trace_coverage'] == 'gateway_seen' and r['observed_attempts']['model']), None))
    calculation = None
    if example:
        request_cost = external_charge({example['trace_id']: example['stage_observations']}, [example], manifest,
                                       {example['trace_id']: example['paid_billing']}, tariffs)
        calculation = {'request_id': example['request_id'], 'trace_id': example['trace_id'],
                       'attempts': example['observed_attempts'], 'usage': example['usage'],
                       'serving_components': request_cost['serving_components'],
                       'known_subtotal_usd': request_cost['serving_external_usd_known_subtotal'],
                       'total_usd': request_cost['serving_external_usd_total']}
    report = {'report_source_sha256': hashlib.sha256(Path(__file__).read_bytes()).hexdigest(),
              'workload_complete': complete, 'expected': len(planned), 'attempted': len(requests),
              'missing_request_ids': sorted(planned-request_ids), 'unexpected_request_ids': sorted(request_ids-planned),
              'groups': groups, 'quantile_definition': QUANTILES,
              'stage_latency_ms': {stage: distribution(values, 'spans') for stage, values in stages.items()},
              'representative_request': calculation,
              'timing_notes': 'TTFT is client time to nonempty validated visible SSE text. JSON, empty or error TTFT is null. '
                              'Server first content is a separate request-relative measurement. Nested stage durations overlap. '
                              'p99 is a small-sample tail indicator.',
              'all_server_outcomes': {stage: dict(Counter(s['outcome'] for group in traces.values() for s in group
                                                          if s['stage'] == stage))
                                      for stage in ('gateway', 'cache', 'model', 'tool_attempt', 'tool', 'fallback')},
              'all_server_retries': {stage: sum(s['is_retry'] for group in traces.values() for s in group
                                                  if s['stage'] == stage) for stage in ('model', 'tool_attempt')},
              'trace_reconciliation': {'matched': sum(r['trace_coverage'] == 'gateway_seen' for r in requests),
                                       'duplicate_log_spans_ignored': duplicates, 'orphan_trace_ids': orphan,
                                       'orphan_observed_model_attempts': sum(s['stage'] == 'model' for t in orphan for s in traces[t])},
              'cost': external_charge(traces, requests, manifest, by_trace, tariffs)}
    return requests, report


def jsonl(path):
    if path.exists():
        with path.open(encoding='utf8') as source:
            for line in source:
                if line.strip():
                    yield json.loads(line)


def save_derived(path, value):
    """Readers should see a complete previous or regenerated report. Never touch measurement journals."""
    with NamedTemporaryFile(mode='w', dir=path.parent, encoding='utf8', delete=False) as out:
        tmp = Path(out.name)
        try:
            out.write(value)
        except BaseException:
            out.close()
            tmp.unlink(missing_ok=True)
            raise
    try:
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def write_report(run_dir):
    directory = Path(run_dir)
    manifest = json.loads((directory/'manifest.json').read_text(encoding='utf8'))
    frozen = directory/'workload.json'
    if not frozen.exists():
        frozen = Path(__file__).resolve().parents[1]/'evals/hw4/benchmark_workload.json'
    workload = json.loads(frozen.read_text(encoding='utf8'))
    if manifest.get('workload_sha256') and manifest['workload_sha256'] != hashlib.sha256(frozen.read_bytes()).hexdigest():
        raise ValueError('workload_changed')
    requests = list(jsonl(directory/'requests.jsonl'))
    if manifest.get('schedule_sha256'):
        schedule = directory/'schedule.json'
        if manifest['schedule_sha256'] != hashlib.sha256(schedule.read_bytes()).hexdigest():
            raise ValueError('schedule_changed')
        positions = {row['request_id']: row for row in json.loads(schedule.read_bytes())}
        for row in requests:
            expected = positions.get(row['request_id'])
            if not expected or any(row.get(k) != v for k, v in expected.items()):
                raise ValueError('client_schedule_mismatch')
    rows, report = aggregate(requests, jsonl(directory/'spans.jsonl'), manifest, workload,
                             jsonl(directory/'billing.jsonl'), jsonl(directory/'reservations.jsonl'),
                             jsonl(directory/'receipt_links.jsonl'))
    save_derived(directory/'records.jsonl', ''.join(json.dumps(r, allow_nan=False)+'\n' for r in rows))
    save_derived(directory/'summary.json', json.dumps(report, indent=2, allow_nan=False)+'\n')
    return report


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('run_dir', type=Path)
    summary = write_report(parser.parse_args().run_dir)
    print(json.dumps({k: summary[k] for k in ('workload_complete', 'attempted', 'expected')}))
    raise SystemExit(0 if summary['workload_complete'] else 2)

"""Capture the same redacted operator view and delivered inbox rows the ASGI assertions verified."""
import argparse
import hashlib
import json
import logging
from pathlib import Path
import subprocess
import sys
import unittest

from hw4.tests.test_operations_api import OperationsApiTests


def demo(evidence):
    root = Path(__file__).resolve().parents[2]
    files = ('evals/hw4/operations_probe.py', 'hw4/tests/test_operations_api.py',
             'hw4/v1.py', 'hw4/observability.py', 'hw4/jobs.py')
    fallback = [{'stage': span['stage'], 'outcome': span['outcome'], 'duration_ms': span['duration_ms'],
                 'trace_id': span['trace_id']} for span in evidence['failed_stream_trace'] if span['stage'] == 'fallback']
    metrics = evidence['metrics']
    return {'kind': 'CONTROLLED_ASGI_FAULT_SIMULATION', 'provider': 'HTTPX mock transport', 'redis': 'in-process',
            'clock': 'monotonic clock with test offset for recovery', 'external_notification': False,
            'inbox': 'temporary local observability/ops-inbox.jsonl, read back during the test',
            'checkout_sha': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=root, text=True).strip(),
            'executed_file_sha256': {p: hashlib.sha256((root/p).read_bytes()).hexdigest() for p in files},
            'observed_wire': evidence['wire'], 'stream_fallback_spans': fallback,
            'inbox_rows_read': evidence['alert_deliveries'], 'error_counts': metrics['errors'],
            'healthy_control': {'outcome': 'answer', 'trace_id': evidence['trace'][0]['trace_id'],
                                'sources_validated': any(s['stage'] == 'output_guardrail' and s['outcome'] == 'validated'
                                                         for s in evidence['trace'])}}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output', type=Path, help='Write a new JSON file instead of stdout')
    parser.add_argument('--demo', action='store_true', help='Show only the observed fallback, local inbox and control')
    args = parser.parse_args()
    if args.demo:
        logging.getLogger('hw4.spans').setLevel(logging.WARNING)
    case = OperationsApiTests('test_outage_delivery_stream_and_accepted_job')
    result = unittest.TextTestRunner(verbosity=1).run(case)
    if not result.wasSuccessful():
        return 1
    evidence = demo(case.evidence) if args.demo else case.evidence
    report = json.dumps(evidence, indent=2, allow_nan=False)
    if args.output:
        with args.output.open('x', encoding='utf-8', newline='\n') as output:
            print(report, file=output)
    elif not args.demo:
        print(report)
    if args.demo:
        wire = evidence['observed_wire']
        print(f"SIMULATION | JSON {wire['json']['http_status']} {wire['json']['error']} | "
              f"Retry-After {wire['retry_after_seconds']} s | trace {wire['json']['trace_id']}")
        terminal = wire['stream_terminal']
        print(f"SSE HTTP {wire['stream_headers_status']} | one terminal error {terminal['error']} | "
              f"fallback {evidence['stream_fallback_spans'][0]['outcome']} | trace {terminal['trace_id']}")
        for row in evidence['inbox_rows_read']:
            print(f"LOCAL TEST INBOX | {row['event']} | {row['recipient']} | {' '.join(row['trace_ids'])}")
        print(evidence['inbox_rows_read'][0]['first_action'])
    return 0


if __name__ == '__main__':
    sys.exit(main())

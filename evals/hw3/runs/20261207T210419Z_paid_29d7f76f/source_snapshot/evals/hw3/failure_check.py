"""Offline fault verification with sanitized evidence; never calls a model."""
import argparse
import hashlib
from importlib.metadata import version
import json
from pathlib import Path
import sys
import unittest
import uuid

from hw3.__main__ import validate
from hw3.contracts import ROOT


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--all', action='store_true')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    path = args.output or ROOT / f'docs/hw3/evidence/failure_boundary_{uuid.uuid4().hex[:12]}.json'
    if path.exists():
        parser.error('Evidence already exists; choose a new output filename.')
    if args.all:
        suite = unittest.defaultTestLoader.discover(str(ROOT/'hw3/tests'))
        module_name = 'test_failure_boundary'
    else:
        suite = unittest.defaultTestLoader.loadTestsFromName('hw3.tests.test_failure_boundary')
        module_name = 'hw3.tests.test_failure_boundary'
    result = unittest.TextTestRunner(verbosity=2).run(suite)
    report = {
        'kind': 'offline_fault_tests_with_real_stdio_disconnect_after_commit',
        'python': sys.version.split()[0], 'mcp_sdk': version('mcp'),
        'tests_run': result.testsRun, 'failures': len(result.failures), 'errors': len(result.errors),
        'passed': result.wasSuccessful(), 'model_calls': 0,
        'human_approval': 'mocked only in tests; no real human decision recorded',
        'database': 'temporary isolated SQLite per subprocess test, removed after test',
        'bootstrap': validate(),
        'locks_sha256': {p: hashlib.sha256((ROOT/p).read_bytes()).hexdigest()
                         for p in ('uv.lock', 'hw2/uv.lock', 'hw3/uv.lock')},
        'scenarios': sys.modules[module_name].EVIDENCE,
    }
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x', encoding='utf-8') as out:
        json.dump(report, out, ensure_ascii=False, indent=2)
        out.write('\n')
    print(json.dumps({'passed': report['passed'], 'tests_run': result.testsRun, 'evidence': str(path)}, ensure_ascii=False))
    return 0 if result.wasSuccessful() else 1


if __name__ == '__main__':
    raise SystemExit(main())

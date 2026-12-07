import argparse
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
    path = args.output or ROOT/f'docs/hw3/evidence/memory_offline_{uuid.uuid4().hex[:12]}.json'
    if path.exists(): parser.error('Choose a new output path; prior evidence is preserved.')
    suite = (unittest.defaultTestLoader.discover(str(ROOT/'hw3/tests')) if args.all else
             unittest.defaultTestLoader.loadTestsFromName('hw3.tests.test_session_memory'))
    module = 'test_session_memory' if args.all else 'hw3.tests.test_session_memory'
    result = unittest.TextTestRunner(verbosity=1).run(suite)
    report = {'kind': 'offline_synthetic_session_memory', 'date': '2026-12-06',
              'passed': result.wasSuccessful(), 'tests': result.testsRun, 'failures': len(result.failures),
              'errors': len(result.errors), 'model_calls': 0, 'bootstrap': validate(),
              'scenarios': sys.modules[module].EVIDENCE}
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x', encoding='utf-8') as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2); stream.write('\n')
    print(json.dumps({'passed': report['passed'], 'tests': report['tests'], 'evidence': str(path)}))
    return 0 if result.wasSuccessful() else 1


if __name__ == '__main__':
    raise SystemExit(main())

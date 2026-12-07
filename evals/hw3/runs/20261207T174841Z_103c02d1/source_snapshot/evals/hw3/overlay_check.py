import argparse
import hashlib
import json
from pathlib import Path
import sys
import unittest
import uuid

from hw3.__main__ import validate
from hw3.contracts import ROOT
from hw3.overlay_rag import OverlayIndex


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--all', action='store_true')
    parser.add_argument('--output', type=Path)
    args = parser.parse_args()
    path = args.output or ROOT/f'docs/hw3/evidence/overlay_{uuid.uuid4().hex[:12]}.json'
    if path.exists(): parser.error('Choose a new evidence filename; existing evidence is preserved.')
    if args.all:
        suite = unittest.defaultTestLoader.discover(str(ROOT/'hw3/tests'))
        module = 'test_overlay_rag'
    else:
        suite = unittest.defaultTestLoader.loadTestsFromName('hw3.tests.test_overlay_rag')
        module = 'hw3.tests.test_overlay_rag'
    result = unittest.TextTestRunner(verbosity=1).run(suite)
    report = {'date': '2026-12-06', 'tests': result.testsRun, 'failures': len(result.failures),
              'errors': len(result.errors), 'passed': result.wasSuccessful(),
              'planner': 'scripted offline adapter, not a live model capability claim',
              'hw2': 'mocked in new flow tests; unchanged production SearchAdventure adapter wired for runtime',
              'model_calls': 0, 'writes': 0, 'bootstrap': validate(),
              'overlay_sha256': OverlayIndex().fingerprint,
              'locks_sha256': {p: hashlib.sha256((ROOT/p).read_bytes()).hexdigest()
                               for p in ('uv.lock', 'hw2/uv.lock', 'hw3/uv.lock')},
              'scenarios': sys.modules[module].EVIDENCE}
    path.parent.mkdir(parents=True, exist_ok=True)
    with path.open('x', encoding='utf-8') as stream:
        json.dump(report, stream, ensure_ascii=False, indent=2)
        stream.write('\n')
    print(json.dumps({'passed': report['passed'], 'tests': report['tests'], 'evidence': str(path)}))
    return 0 if result.wasSuccessful() else 1


if __name__ == '__main__':
    raise SystemExit(main())

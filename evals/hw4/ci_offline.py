"""Run HW4 unittest discovery against a tiny synthetic publication corpus."""
import json
import os
from pathlib import Path
import socket
import sys
import tempfile
import unittest
from unittest.mock import patch


class NetworkGuard:
    """Remember attempted I/O even if a library catches the raised error."""
    def __init__(self):
        self.attempts = 0

    def audit(self, event, args):
        if event not in ('socket.connect', 'socket.sendto', 'socket.sendmsg', 'socket.getaddrinfo'):
            return
        if event != 'socket.getaddrinfo' and args[0].family not in (socket.AF_INET, socket.AF_INET6):
            return
        if os.name == 'nt' and event == 'socket.connect':
            # Windows implements the asyncio wakeup socket pair with a temporary
            # loopback descriptor. This exemption is specific to stdlib socketpair.
            frame = sys._getframe(1)
            while frame:
                if frame.f_globals.get('__name__') == 'socket' and frame.f_code.co_name == '_fallback_socketpair':
                    return
                frame = frame.f_back
        self.attempts += 1
        raise RuntimeError('offline_suite_attempted_network_io')


def write_fixture(root):
    """These three passages are authored test data; no document download or index."""
    docs = []
    chunks = []
    cases = (
        ('dm_redwater_nell_vey', 'Nell Vey', [
            ('meeting-nell', 'Nell Vey works at the west landing.'),
            ('second-bell-crossing', 'A square in the ledger means freight.')]),
        ('dm_witchlight_borrowed_echo_booth', 'The Borrowed Echo Booth', [
            ('closing-chime', 'The booth bell closes the stall.')]),
    )
    for i, (doc_id, title, sections) in enumerate(cases, 1):
        doc = dict(document_id=doc_id, title=title, version='1.0', adventure_group='Fixture',
                   public_index_eligible=True, publication_status='approved', source_type='html',
                   raw_sha256=str(i)*64, normalized_sha256=str(i)*64)
        docs.append(doc)
        for anchor, text in sections:
            chunks.append(dict(doc, chunk_id='fixture-'+anchor, locator=doc_id+'.html', pages=[],
                               sections=[{'section':anchor, 'anchor':anchor}], text=text))
    data = root/'data/hw2'
    data.mkdir(parents=True)
    for name, rows in (('manifest', docs), ('chunks', chunks)):
        (data/(name+'.jsonl')).write_text(''.join(json.dumps(r)+'\n' for r in rows), encoding='utf-8')


def main():
    guard = NetworkGuard()
    sys.addaudithook(guard.audit)
    from hw4 import public_output

    with tempfile.TemporaryDirectory() as folder:
        fixture = Path(folder)
        write_fixture(fixture)
        with patch.object(public_output, 'ROOT', fixture):
            suite = unittest.defaultTestLoader.discover('hw4/tests')
            result = unittest.TextTestRunner(verbosity=1).run(suite)
    print(f'HW4 discovery: {result.testsRun} tests; {len(result.skipped)} skipped; '
          f'{guard.attempts} attempted IP/DNS operations in the test interpreter.', flush=True)
    return int(not result.wasSuccessful() or bool(result.skipped) or not result.testsRun or guard.attempts > 0)


if __name__ == '__main__':
    sys.exit(main())

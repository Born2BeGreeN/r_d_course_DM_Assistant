"""Exercise the HW2 subprocess protocol using isolated synthetic ranking inputs."""
from collections import Counter
import asyncio
from io import BytesIO
import json
import os
import subprocess
import sys
from types import SimpleNamespace
from tempfile import TemporaryDirectory
import unittest
from unittest.mock import Mock
from uuid import uuid4

from hw3.contracts import ROOT, encode
from hw4.retrieval_guard import GuardedSearch, serve_timed
from hw4.search_timing import ADAPTER_VERSION, decode_timed_result


def synthetic_worker_check(*, stdio=False):
    from hw2.retrieval import Search, QdrantClient, models, np, tokens

    check = unittest.TestCase()
    texts = ('Map of amber', 'Map of bronze', 'Map of copper')
    ranks = dict(zip(texts, [0.1, 0.9, 0.6]))
    rows = [dict(chunk_id=f'fixture-{i}', document_id='fixture-atlas', title='Fixture',
                 text=text, version=None, raw_sha256='e'*64, source_type='markdown',
                 locator='fixture.md', pages=[], sections=[]) for i, text in enumerate(texts)]

    def score(query, passages):
        if query == 'Unavailable ranker':
            raise RuntimeError('synthetic-sensitive-error@example.test')
        return [ranks[text] for text in passages], [4] * len(passages)

    def make_search():
        # The encoder and reranker are controlled. Filtering, Qdrant, BM25,
        # fusion, score ordering, projection and the child loop are the real code.
        search = object.__new__(Search)
        search.identity = 'a'*64
        search.encoder = SimpleNamespace(encode=lambda *_: np.array([[1.0, 0.0]]))
        search.reranker = SimpleNamespace(score=score)
        search.lexical = {'documents': rows, 'terms': {r['chunk_id']: Counter(tokens(r['text'])) for r in rows}}
        search.client = QdrantClient(':memory:')
        search.client.create_collection('chunks', vectors_config=models.VectorParams(
            size=2, distance=models.Distance.COSINE))
        search.client.upsert('chunks', points=[models.PointStruct(id=i, payload=row, vector=vec)
                              for i, (row, vec) in enumerate(zip(rows, [[1.,0.], [0.,1.], [.5,.5]]))])
        return search

    def make_guarded(timings):
        return GuardedSearch(make_search(), {r['chunk_id']: r for r in rows}, (), tokens, timings=timings)

    if stdio:
        return serve_timed(sys.stdin.buffer, sys.stdout.buffer, make_guarded)

    baseline = make_search()
    try:
        report = baseline.query('Map', mode='hybrid_rerank')
    finally:
        baseline.close()
    before = [r['chunk_id'] for r in report['results']]
    check.assertEqual(['fixture-1', 'fixture-2', 'fixture-0'], before)
    check.assertNotEqual(before, [row[0] for row in report['dense_candidates']])
    requests = [{'query': 'Map', 'filters': {}},
                {'query': 'Map', 'filters': {'document_id': 'other-fixture'}},
                {'query': 'Unavailable ranker', 'filters': {}},
                {'query': 'Map', 'filters': {}}]
    reader = BytesIO(b''.join(encode(req) + b'\n' for req in requests))
    writer = BytesIO()
    serve_timed(reader, writer, make_guarded)
    frames = writer.getvalue().splitlines()
    check.assertEqual(len(requests), len(frames))
    check.assertNotIn(b'synthetic-sensitive-error', writer.getvalue())

    def unpack(frame):
        spans = []
        result = decode_timed_result(frame, lambda *row: spans.append(row))
        return result, spans

    result, spans = unpack(frames[0])
    after = [r['chunk_id'] for r in result['results']]
    check.assertEqual(before, after)
    expected_stages = ['query_embedding', 'retrieval', 'rerank', 'input_guardrail']
    check.assertEqual([(stage, 'ok') for stage in expected_stages], [(s, o) for s, o, ms in spans])
    check.assertTrue(all(ms >= 0 for s, o, ms in spans))
    check.assertEqual([], unpack(frames[1])[0]['results'])
    check.assertEqual(['input_guardrail'], [s for s, _, _ in unpack(frames[1])[1]])
    failed, failure_spans = unpack(frames[2])
    check.assertEqual('error', failed['status'])
    check.assertEqual([('query_embedding','ok'), ('retrieval','ok'), ('rerank','failed')],
                      [(s, o) for s, o, _ in failure_spans])
    check.assertEqual(spans[0][:2], unpack(frames[3])[1][0][:2])
    check.assertEqual(result, unpack(frames[3])[0])
    return {'adapter': ADAPTER_VERSION, 'control': 'offline_synthetic_qdrant',
            'before_ids': before, 'after_ids': after, 'spans_ms': spans, 'status': 'PASS'}


def synthetic_native():
    from hw4.service import OwnedSearchAdventure
    native = OwnedSearchAdventure()
    native.worker_module = 'hw4.tests.test_search_timing'
    return native


class SearchTimingTests(unittest.IsolatedAsyncioTestCase):
    def test_child_matches_frozen_order_and_times_only_executed_work(self):
        from hw4.service import OwnedSearchAdventure
        python = ROOT / ('hw2/.venv/Scripts/python.exe' if os.name == 'nt' else 'hw2/.venv/bin/python')
        env = OwnedSearchAdventure().worker_environment(os.environ) | {'PYTHONUTF8':'1', 'PYTHONNOUSERSITE':'1'}
        run = subprocess.run([str(python), '-m', 'hw4.tests.test_search_timing', '--child-control'],
                             env=env, cwd=ROOT, capture_output=True, text=True, timeout=60)
        self.assertEqual(0, run.returncode, run.stderr)
        self.assertEqual('PASS', json.loads(run.stdout)['status'])

    async def test_child_spans_keep_the_request_trace_on_shared_owner(self):
        from hw4.observability import Observability
        from hw4.service import SearchOwner
        directory = self.enterContext(TemporaryDirectory())
        obs = Observability(directory)
        owner = SearchOwner(synthetic_native)
        await owner.start()
        self.addAsyncCleanup(owner.close)

        async def turn(filters):
            trace = uuid4().hex
            with obs.bind(trace, 'ask'):
                await owner.search({'query':'Map', 'filters':filters}, 'A', 15, public=True)
            return obs.trace(trace)

        with self.assertLogs('hw4.spans', level='INFO') as logs:
            ranked, empty = await asyncio.gather(turn({}), turn({'document_id':'other-fixture'}))
        self.assertNotEqual(ranked[0]['trace_id'], empty[0]['trace_id'])
        self.assertEqual(['search_queue','query_embedding','retrieval','rerank','input_guardrail','input_guardrail','search'],
                         [s['stage'] for s in ranked])
        self.assertEqual(['search_queue','input_guardrail','input_guardrail','search'], [s['stage'] for s in empty])
        self.assertTrue(all(s['outcome'] == 'ok' for s in ranked + empty))
        self.assertNotIn('fixture', str(logs.output))
        self.assertNotIn('Map', str(logs.output))

    def test_untrusted_timing_frame_cannot_export_text_or_partial_spans(self):
        ok = {'contract_version':'1.0.0', 'index_id':'a'*64, 'status':'ok', 'results':[]}
        frame = {'adapter':ADAPTER_VERSION, 'result':ok, 'stages':[['retrieval','ok',10]]}
        self.assertEqual(ok, decode_timed_result(encode(frame), Mock()))
        for bad in [['email@example.test','ok',1], ['rerank','email@example.test',1],
                    ['rerank','ok',True], ['rerank','ok',-1], ['rerank','ok',2**64],
                    ['retrieval','ok',1]]:
            emit = Mock()
            with self.subTest(bad=bad), self.assertRaises(ValueError):
                decode_timed_result(encode(dict(frame, stages=[*frame['stages'],bad])), emit)
            emit.assert_not_called()


if __name__ == '__main__' and sys.argv[1:] == ['--child-control']:
    print(json.dumps(synthetic_worker_check(), indent=2))
elif __name__ == '__main__' and not sys.argv[1:]:
    synthetic_worker_check(stdio=True)

"""Private HW2 child process for a benchmark snapshot. Never execute a network fetch."""
from contextlib import closing
from pathlib import Path
from types import SimpleNamespace
import json
import os
import shutil
import sqlite3
import sys

from hw3.contracts import decode, encode
from hw4.search_timing import ADAPTER_VERSION, SearchTimings, validate_timed_result


def prepare_snapshot(target):
    from hw2 import retrieval, reranker

    index, fingerprint = retrieval.fingerprint()
    src = retrieval.DATA / 'indexes' / index
    ready = json.loads((src / 'ready.json').read_bytes())
    if ready['index_id'] != index or ready['lexical_sha256'] != retrieval.digest(src / 'bm25.json'):
        raise ValueError('frozen_index_changed')
    encoder = retrieval.MODEL
    ranker = reranker.MODEL
    files = {retrieval.DATA / 'models' / encoder['sha256'] / 'model.onnx': encoder['sha256']}
    for file, digest in ranker['files'].items():
        files[retrieval.DATA / 'models' / ranker['revision'] / file] = digest
    if any(retrieval.digest(path) != expected for path, expected in files.items()):
        raise ValueError('frozen_model_changed')
    # The live Qdrant owner may have its index open. SQLite's online backup
    # snapshots committed vectors consistently without opening a second owner.
    target.mkdir(exist_ok=False)
    relative = Path('collection/chunks/storage.sqlite')
    (target / relative).parent.mkdir(parents=True)
    shutil.copyfile(src / 'qdrant/meta.json', target / 'meta.json')
    with closing(sqlite3.connect((src/'qdrant'/relative).as_uri() + '?mode=ro', uri=True)) as reader:
        with closing(sqlite3.connect(target/relative)) as writer:
            reader.backup(writer)
    return {'index_id': index, 'index_inputs': fingerprint['files'],
            'lexical_sha256': ready['lexical_sha256'], 'qdrant_snapshot_sha256': retrieval.digest(target/relative),
            'query_embedding': encoder, 'reranker': ranker, 'timing_adapter': ADAPTER_VERSION,
            'usage_adapter': 'onnx-attention-mask-v1'}


class MeasuredTimings(SearchTimings):
    def __init__(self):
        super().__init__()
        self.usage = {}

    def observe_session(self, model, stage):
        session = model.session

        def run(outputs, inputs):
            mask = inputs['attention_mask']
            # Only the three integers cross the process boundary. Count the
            # actual feed after tokenization, truncation and batching.
            counts = self.usage.setdefault(stage, [0, 0, 0])
            counts[0] += 1
            counts[1] += int(mask.shape[0])
            counts[2] += int(mask.sum())
            return session.run(outputs, inputs)

        model.session = SimpleNamespace(get_inputs=session.get_inputs, run=run)

    def attach(self, search):
        from hw2.reranker import Reranker

        self.observe_session(search.encoder, 'query_embedding')
        ranker = search.reranker

        def score(query, passages):
            nonlocal ranker
            if ranker is None:
                ranker = Reranker()
                self.observe_session(ranker, 'rerank')
            return ranker.score(query, passages)

        if ranker is not None:
            self.observe_session(ranker, 'rerank')
        search.reranker = SimpleNamespace(score=score)
        super().attach(search)

    def encode_result(self, result):
        try:
            return encode({'adapter': ADAPTER_VERSION, 'stages': self.stages, 'result': result,
                           'onnx_usage': self.usage})
        finally:
            self.usage.clear()
            self.stages.clear()


def decode_measured_result(raw, emit):
    frame = decode(raw)
    usage = frame.pop('onnx_usage', None) if isinstance(frame, dict) else None
    if not isinstance(usage, dict) or not set(usage) <= {'query_embedding', 'rerank'}:
        raise ValueError('invalid_benchmark_usage')
    for counts in usage.values():
        if (type(counts) is not list or len(counts) != 3
                or not all(type(n) is int and 0 < n <= 2**32 for n in counts)):
            raise ValueError('invalid_benchmark_usage')

    def measured(stage, outcome, duration_ms):
        if stage in ('query_embedding', 'rerank'):
            calls, items, tokens = usage.get(stage, (0, 0, 0))
            emit(stage, outcome, duration_ms, onnx_calls=calls, items=items, input_tokens=tokens)
        else:
            emit(stage, outcome, duration_ms)

    return validate_timed_result(frame, measured)


def serve_snapshot(snapshot):
    from hw2 import retrieval
    from hw3.search_worker import serve
    from hw4.retrieval_guard import factory, project_report

    index, _ = retrieval.fingerprint()
    source = retrieval.DATA / 'indexes' / index / 'qdrant'
    real_qdrant = retrieval.QdrantClient

    def open_snapshot(*, path):
        if Path(path) != source or not (snapshot/'meta.json').is_file():
            raise ValueError('unexpected_benchmark_index')
        return real_qdrant(path=str(snapshot))

    # Process-local path adapter. Frozen Search, encoder, BM25/RRF, Qdrant,
    # policy projection and reranker still execute their production methods.
    retrieval.QdrantClient = open_snapshot
    try:
        timings = MeasuredTimings()
        serve(sys.stdin.buffer, sys.stdout.buffer, lambda: factory(timings),
              project_report=lambda report: project_report(report, timings), encode_result=timings.encode_result)
    finally:
        retrieval.QdrantClient = real_qdrant


if __name__ == '__main__':
    if len(sys.argv) == 3 and sys.argv[1] == '--prepare':
        print(json.dumps(prepare_snapshot(Path(sys.argv[2]))))
    elif len(sys.argv) == 1:
        serve_snapshot(Path(os.environ['HW4_BENCH_QDRANT']))
    else:
        raise SystemExit(2)

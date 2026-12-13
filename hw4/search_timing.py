"""Timing of frozen HW2 call sites in the single-owner search subprocess."""
from contextlib import contextmanager
from time import perf_counter_ns
from types import SimpleNamespace

from hw3.contracts import decode, encode, validate


ADAPTER_VERSION = 'hw4-search-timing-v1'
STAGES = ('query_embedding', 'retrieval', 'rerank', 'input_guardrail')


class SearchTimings:
    def __init__(self):
        self.stages = []
        self.retrieval_started = None

    def attach(self, search):
        # Replace only the per-instance collaborators used by frozen Search.query.
        # Keep native constructor laziness, parameters, return values and exceptions.
        self.encoder = search.encoder
        self.client = search.client
        self.reranker = search.reranker
        search.encoder = SimpleNamespace(encode=self.encode_query)
        search.client = SimpleNamespace(query_points=self.query_points, close=self.client.close)
        search.reranker = SimpleNamespace(score=self.score)

    @contextmanager
    def measure(self, stage):
        started = perf_counter_ns()
        try:
            yield
        except Exception:
            self.stages.append((stage, 'failed', perf_counter_ns() - started))
            raise
        else:
            self.stages.append((stage, 'ok', perf_counter_ns() - started))

    def encode_query(self, *args, **kwargs):
        with self.measure('query_embedding'):
            return self.encoder.encode(*args, **kwargs)

    def query_points(self, *args, **kwargs):
        # The candidate interval starts at the actual Qdrant call. Frozen HW2
        # then computes dense ranks, BM25 and RRF before calling score().
        self.retrieval_started = perf_counter_ns()
        return self.client.query_points(*args, **kwargs)

    def finish_retrieval(self, outcome):
        if self.retrieval_started is not None:
            self.stages.append(('retrieval', outcome, perf_counter_ns() - self.retrieval_started))
            self.retrieval_started = None

    def score(self, *args, **kwargs):
        self.finish_retrieval('ok')
        with self.measure('rerank'):
            if self.reranker is None:
                from hw2.reranker import Reranker
                self.reranker = Reranker()
            return self.reranker.score(*args, **kwargs)

    def encode_result(self, result):
        try:
            return encode({'adapter': ADAPTER_VERSION, 'stages': self.stages, 'result': result})
        finally:
            self.stages.clear()


def decode_timed_result(raw, emit):
    return validate_timed_result(decode(raw), emit)


def validate_timed_result(frame, emit):
    if (not isinstance(frame, dict) or set(frame) != {'adapter', 'stages', 'result'} or
            frame['adapter'] != ADAPTER_VERSION):
        raise ValueError('Invalid search timing envelope')
    result = validate('search_adventure', 'output', frame['result'])
    stages = frame['stages']
    if not isinstance(stages, list) or len(stages) > len(STAGES):
        raise ValueError('Invalid search timing count')
    seen = set()
    for row in stages:
        if not isinstance(row, list) or len(row) != 3:
            raise ValueError('Invalid search timing row')
        stage, outcome, elapsed_ns = row
        outcomes = ('ok', 'untrusted_retrieval') if stage == 'input_guardrail' else ('ok', 'failed')
        if (stage not in STAGES or stage in seen or outcome not in outcomes or
                type(elapsed_ns) is not int or not 0 <= elapsed_ns < 2**63):
            raise ValueError('Invalid search timing metadata')
        seen.add(stage)
    for stage, outcome, elapsed_ns in stages:
        emit(stage, outcome, elapsed_ns / 1_000_000)
    return result

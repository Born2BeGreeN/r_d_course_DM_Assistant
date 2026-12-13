"""HW4-only local HW2 interpreter entry point. The prebuilt index stays read-only."""
from collections import Counter
import json
import os
import sys
from time import perf_counter_ns

from hw3.contracts import failure
from hw3.search_worker import project, serve
from hw4.privacy import instruction_like, redact_nested
from hw4.public_output import document_hash, projected_chunk, public_corpus
from hw4.search_timing import SearchTimings


class RetrievedInstruction(RuntimeError):
    def __init__(self):
        super().__init__('untrusted_retrieval')


def instruction_in(value, depth=0):
    if depth >= 64:
        return True
    if isinstance(value, str):
        if instruction_like(value):
            return True
        if value.lstrip().startswith(('{', '[')):
            try:
                nested = json.loads(value)
            except RecursionError:
                return True
            except ValueError:
                pass
            else:
                return instruction_in(nested, depth+1)
        return False
    if isinstance(value, dict):
        return any(instruction_like(key) or instruction_in(item, depth+1) for key, item in value.items())
    if isinstance(value, (list, tuple)):
        return any(instruction_in(item, depth+1) for item in value)
    return False


_WITHHELD = '[WITHHELD_UNTRUSTED_PASSAGE]'
BLOCKED_ERROR = {'code': 'RETRIEVAL_ERROR', 'message': 'untrusted_retrieval'}


class GuardedSearch:
    """Run the frozen retriever over an in-memory projection of approved chunks.

    HW2 encodes the incoming query and reranks lexical-document text. The vector
    database is an existing index; this service never builds or embeds a corpus.
    """
    def __init__(self, search, approved, blocked_docs, tokenize, *, timings=None):
        self.search = search
        self.timings = timings
        safe_rows = []
        for row in search.lexical['documents']:
            safe = projected_chunk(row)
            if (safe is None or safe != approved.get(row['chunk_id']) or
                    document_hash(row['document_id']) in blocked_docs):
                continue
            if instruction_in(row):
                safe['text'] = _WITHHELD
            safe_rows.append(safe)
        self.search.lexical = {'documents': safe_rows,
                               'terms': {r['chunk_id']: dict(Counter(tokenize(r['text']))) for r in safe_rows}}
        if timings is not None:
            timings.attach(search)

    def query(self, query, *, filters, **options):
        try:
            report = self.search.query(redact_nested(query), filters=redact_nested(filters), **options)
        except Exception:
            if self.timings is not None:
                self.timings.finish_retrieval('failed')
            raise
        if self.timings is not None:
            self.timings.finish_retrieval('ok')
        return report

    def close(self):
        self.search.close()


def factory(timings=None):
    # Only the pinned HW2 interpreter imports its ONNX and Qdrant dependencies.
    from hw2.retrieval import Search, tokens

    blocked_docs = frozenset(filter(None, os.environ.get('HW4_EXCLUDED_DOCUMENT_HASHES', '').split(',')))
    search = Search()
    try:
        return GuardedSearch(search, public_corpus(blocked_docs)[1], blocked_docs, tokens, timings=timings)
    except BaseException:
        search.close()
        raise


def project_report(report, timings=None):
    started = perf_counter_ns()
    withheld = any(r['text'] == _WITHHELD for r in report['results'])
    if timings is not None:
        timings.stages.append(('input_guardrail', 'untrusted_retrieval' if withheld else 'ok',
                               perf_counter_ns() - started))
    if withheld:
        return failure(BLOCKED_ERROR['code'], BLOCKED_ERROR['message'])
    return project(report)


def serve_timed(reader, writer, make_search=factory):
    timings = SearchTimings()
    serve(reader, writer, lambda: make_search(timings),
          project_report=lambda report: project_report(report, timings), encode_result=timings.encode_result)


if __name__ == '__main__':
    serve_timed(sys.stdin.buffer, sys.stdout.buffer)

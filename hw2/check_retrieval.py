"""Focused checks using the actual persisted index; synthetic fixtures test edge rules."""

import json
from pathlib import Path

from hw2.retrieval import Search, bm25, encoded, rank, scope, tokens


def main():
    assert tokens("Nell Vey, café, Kyiv-24, 123, Ім’я") == [
        "nell", "vey", "café", "kyiv-24", "123", "ім’я"]
    tied = [("b", .5), ("a", .5)]
    assert rank(tied) == rank(list(reversed(tied))) == [("a", .5), ("b", .5)]
    # Synthetic fixtures exercise ambiguity and ties, never retrieval evidence.
    fixtures = [{"chunk_id": "a", "document_id": "one", "version": "1.0", "raw_sha256": "old"},
                {"chunk_id": "b", "document_id": "one", "version": "2.0", "raw_sha256": "new"}]
    try:
        scope(fixtures, {})
    except ValueError:
        pass
    else:
        raise AssertionError("Ambiguous editions must require an explicit version")
    assert scope(fixtures, {"version": "1.0"}) == fixtures[:1]
    assert scope(fixtures, {"version": "missing"}) == []
    lexical = {"terms": {"b": {"nell": 1}, "a": {"nell": 1}, "excluded": {"nell": 2}}}
    assert [r[0] for r in bm25(lexical, ["b", "a"], "Nell")] == ["a", "b"]
    search = Search()
    try:
        checks = []
        query = "Nell Vey"
        scopes = [
            {"document_id": "dm_redwater_nell_vey"},
            {"adventure_group": "pdf_ed1f6f3fe3a8590a550a"},
            {"source_type": "html"},
            {"version": "0.9"},
            {"document_id": "dm_redwater_nell_vey", "source_type": "html", "version": "1.0"},
            {"document_id": "missing-document"},
            {"source_type": "html", "version": "0.9"},
        ]
        all_rows = search.lexical["documents"]
        for filters in scopes:
            expected = {r["chunk_id"] for r in scope(all_rows, filters)}
            report = search.query(query, filters, top_k=2, candidates=2)
            for branch in ("dense_candidates", "bm25_candidates"):
                assert all(key in expected for key, _ in report[branch])
            assert all(r["chunk_id"] in expected for r in report["results"])
            assert report["eligible_chunks"] == len(expected)
            assert len(report["dense_candidates"]) == min(2, len(expected))
            if not expected:
                assert report["results"] == report["fusion"] == []
            checks.append(dict(filters=filters, eligible=len(expected), passed=True))
        first = search.query(query, scopes[0])
        second = search.query(query, scopes[0])
        assert encoded(first) == encoded(second)
        try:
            search.encoder.encode(["word " * 1000], "query: ")
        except ValueError:
            pass
        else:
            raise AssertionError("Over-limit query was accepted")
        evidence = dict(index_id=search.identity, actual_index_checks=checks,
                        repeat_query_identical=True, over_limit_rejected=True,
                        synthetic_version_and_tie_checks=True, unicode_tokenization=True)
        path = Path("results/hw2/retrieval_checks.json")
        path.write_bytes(encoded(evidence) + b"\n")
        print(json.dumps(evidence, indent=2))
    finally:
        search.close()


if __name__ == "__main__":
    main()

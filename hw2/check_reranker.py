"""Real CPU reranker smoke with frozen development protocol and no quality metrics."""

import json
from pathlib import Path

from hw2.retrieval import Search, encoded, rank, scope
from hw2.retrieval_review import validate


def main():
    questions, protocol = validate()
    # These synthetic metadata records check document isolation independently of inference.
    siblings = [
        dict(document_id="episode_a", adventure_group="shared", version="1.0", raw_sha256="a"),
        dict(document_id="episode_b", adventure_group="shared", version="1.0", raw_sha256="b"),
    ]
    assert scope(siblings, {"document_id": "episode_a"}) == siblings[:1]
    assert len(scope(siblings, {"adventure_group": "shared"})) == 2
    assert rank([("b", 1.), ("a", 1.)]) == [("a", 1.), ("b", 1.)]
    search = Search()
    logs = []
    try:
        for question in [q for q in questions if q["question_id"] in ("dev09", "dev11")]:
            runs = [search.query(question["question"], question["filters"], mode,
                                 protocol["top_k"], protocol["branch_candidates"])
                    for mode in protocol["modes"]]
            baseline = runs[0]
            for run in runs:
                assert run["index_id"] == protocol["index_id"]
                assert [(key, round(score, 10)) for key, score in run["dense_candidates"]] == [
                    (key, round(score, 10)) for key, score in baseline["dense_candidates"]]
                assert run["bm25_candidates"] == baseline["bm25_candidates"]
                assert run["hybrid_pool_ids"] == baseline["hybrid_pool_ids"]
                assert len(run["results"]) == 5
            reranked = runs[2]
            assert len(reranked["reranked_candidates"]) == 20
            assert {r["chunk_id"] for r in reranked["reranked_candidates"]} == set(reranked["hybrid_pool_ids"])
            if question["filters"].get("document_id"):
                assert all(r["document_id"] == question["filters"]["document_id"] for r in reranked["results"])
            repeated = search.query(question["question"], question["filters"], "hybrid_rerank", 5, 20)
            assert repeated["hybrid_pool_ids"] == reranked["hybrid_pool_ids"]
            assert [r["chunk_id"] for r in repeated["reranked_candidates"]] == [
                r["chunk_id"] for r in reranked["reranked_candidates"]]
            assert all(abs(a["score"] - b["score"]) < 1e-6 for a, b in zip(
                repeated["reranked_candidates"], reranked["reranked_candidates"]))
            logs.append(dict(question_id=question["question_id"], runs=runs))
        assert search.query("Nell", {"document_id": "absent"}, "hybrid_rerank")["results"] == []
        try:
            search.reranker.score("query " * 1000, ["passage"])
        except ValueError:
            pass
        else:
            raise AssertionError("Oversize pair accepted")
        report = dict(protocol=protocol, labels_status="pending_human_review",
                      same_candidate_pools=True, stable_ranks=True, sibling_scope_check=True,
                      over_limit_pair_rejected=True, empty_scope_check=True, samples=logs)
        path = Path("results/hw2/reranker_smoke_20261125.json")
        with path.open("xb") as stream:
            stream.write(encoded(report) + b"\n")
        print(json.dumps(dict(unique_query_candidate_pairs=40, evaluated_pairs_including_repeat=80,
                              sample_questions=2, checks_passed=True,
                              output=str(path))))
    finally:
        search.close()


if __name__ == "__main__":
    main()

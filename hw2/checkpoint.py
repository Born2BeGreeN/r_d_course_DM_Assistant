"""Reviewed development retrieval checkpoint and inference-free consistency checks."""

import argparse
import csv
from datetime import datetime, timezone
import hashlib
import io
import json
from pathlib import Path
import platform
import statistics
from time import perf_counter

import numpy as np

from hw2.retrieval import DATA, ROOT, Search, digest, encoded, rank, scope
from hw2.reranker import Reranker
from hw2.retrieval_review import DIRECTORY, validate
from hw2.sources import coverage


def score(question, results):
    positions = {r["chunk_id"]: i for i, r in enumerate(results[:5], 1)}
    units = {}
    for evidence in question["required_evidence"]:
        key = (evidence["document_id"], evidence["start"], evidence["end"])
        units.setdefault(key, set()).update(evidence["alternative_chunk_ids"])
    unit_ranks = []
    for key, alternatives in units.items():
        hits = sorted(positions[c] for c in alternatives if c in positions)
        unit_ranks.append(dict(document_id=key[0], start=key[1], end=key[2],
                               alternative_chunk_ids=sorted(alternatives), hit_ranks=hits,
                               first_rank=min(hits) if hits else None))
    numerator = sum(u["first_rank"] is not None for u in unit_ranks)
    first = min((u["first_rank"] for u in unit_ranks if u["first_rank"] is not None), default=None)
    return dict(found_units=numerator, required_units=len(units), recall_at_5=numerator / len(units),
                mrr_at_5=1 / first if first else 0, first_relevant_rank=first, evidence_units=unit_ranks)


def summarize(records, modes):
    summary = {}
    for mode in modes:
        rows = [r for r in records if r["retrieval"]["mode"] == mode]
        latencies = [r["latency_s"] for r in rows]
        summary[mode] = dict(
            questions=len(rows),
            macro_recall_at_5=statistics.mean(r["metrics"]["recall_at_5"] for r in rows),
            macro_mrr_at_5=statistics.mean(r["metrics"]["mrr_at_5"] for r in rows),
            found_units=sum(r["metrics"]["found_units"] for r in rows),
            required_units=sum(r["metrics"]["required_units"] for r in rows),
            latency_mean_s=statistics.mean(latencies),
            latency_p50_s=float(np.quantile(latencies, .5)),
            latency_p95_s=float(np.quantile(latencies, .95)))
    return summary


def choose(summary, modes):
    # Prefer the simplest strategy if quality is identical on the development set.
    return min(modes, key=lambda mode: (-summary[mode]["macro_recall_at_5"],
                                       -summary[mode]["macro_mrr_at_5"], modes.index(mode)))


def run(directory):
    reviews = json.loads((DIRECTORY / "reviews.json").read_bytes())
    remaining = [r["question_id"] for r in reviews if r["status"] != "approved"]
    expected = {q["question_id"] for q in map(json.loads, (DIRECTORY / "questions.jsonl").read_bytes().splitlines())}
    remaining += sorted(expected - {r["question_id"] for r in reviews})
    if remaining:
        raise ValueError("Human review required for: " + ", ".join(sorted(set(remaining))))
    questions, protocol = validate(require_approved=True)
    gate = coverage(list(map(json.loads, (DATA / "sources.jsonl").read_bytes().splitlines())))
    if gate["course_data_gate"] != "complete":
        raise ValueError("Corpus gate failed")
    directory.mkdir(parents=True, exist_ok=False)
    inputs = {str(p.relative_to(ROOT)).replace("\\", "/"): digest(p) for p in [
        DIRECTORY / "questions.jsonl", DIRECTORY / "reviews.json", DIRECTORY / "protocol.json",
        DATA / "sources.jsonl", DATA / "chunks.jsonl", DATA / "manifest.jsonl",
        ROOT / "hw2/checkpoint.py", ROOT / "hw2/retrieval_review.py"]}
    start = perf_counter()
    search = Search()
    records = []
    try:
        search.reranker = Reranker()
        setup = perf_counter() - start
        warm_start = perf_counter()
        for mode in protocol["modes"]:
            search.query(questions[0]["question"], questions[0]["filters"], mode, 5, 20)
        warmup = perf_counter() - warm_start
        with (directory / "queries.jsonl").open("xb") as stream:
            for index, question in enumerate(questions):
                modes = protocol["modes"]
                order = modes[index % 3:] + modes[:index % 3]
                for mode in order:
                    started = perf_counter()
                    result = search.query(question["question"], question["filters"], mode, 5, 20)
                    latency = perf_counter() - started
                    record = dict(question_id=question["question_id"], latency_s=latency,
                                  retrieval=result, metrics=score(question, result["results"]))
                    stream.write(encoded(record) + b"\n")
                    stream.flush()
                    records.append(record)
    finally:
        search.close()
    for name, checksum in inputs.items():
        if digest(ROOT / name) != checksum:
            raise ValueError("Input changed during checkpoint")
    summary = summarize(records, protocol["modes"])
    report = dict(status="complete", completed_at=datetime.now(timezone.utc).isoformat(),
                  protocol=protocol, input_sha256=inputs, corpus_gate=gate, summary=summary,
                  selected_mode=choose(summary, protocol["modes"]),
                  selection_rule="macro Recall@5, then MRR@5, then simpler mode in protocol order",
                  latency_protocol="One measured run per question/mode after warmup; balanced rotating order. Includes query embedding and ranking; excludes loading and warmup.",
                  setup_s=setup, warmup_s=warmup, warmup_calls=3,
                  platform=platform.platform(), processor=platform.processor(),
                  queries_sha256=digest(directory / "queries.jsonl"))
    (directory / "report.json").write_bytes(encoded(report) + b"\n")
    filters = {q["question_id"]: q["filters"] for q in questions}
    strategy = dict(
        mode=report["selected_mode"], index_id=protocol["index_id"], top_k=5,
        branch_candidates=20, rerank_pool=20, tie_rule=protocol["tie_rule"],
        questions_sha256=protocol["questions_sha256"], chunks_sha256=protocol["chunks_sha256"],
        manifest_sha256=protocol["manifest_sha256"],
        reviews_sha256=digest(DIRECTORY / "reviews.json"),
        filter_policy="exact_metadata_AND_before_candidates; explicit_document_id_for_named_episode; reject_conflicting_editions",
        development_filters=filters, filter_set_sha256=hashlib.sha256(encoded(filters)).hexdigest(),
        relevance_threshold=None, abstention_threshold=None,
        threshold_status="not_calibrated",
        threshold_reason="Development set contains only answerable questions; no abstention or relevance cutoff calibrated.",
        report_sha256=digest(directory / "report.json"))
    strategy["strategy_id"] = hashlib.sha256(encoded(strategy)).hexdigest()
    (directory / "selected_strategy.json").write_bytes(encoded(strategy) + b"\n")
    output = io.StringIO(newline="")
    writer = csv.writer(output)
    writer.writerow(["question_id", "mode", "found_units", "required_units", "recall_at_5", "mrr_at_5",
                     "first_relevant_rank", "unit_hit_ranks", "returned_chunk_ids", "latency_s"])
    for record in records:
        m = record["metrics"]
        writer.writerow([record["question_id"], record["retrieval"]["mode"], m["found_units"], m["required_units"],
                         m["recall_at_5"], m["mrr_at_5"], m["first_relevant_rank"],
                         json.dumps([u["hit_ranks"] for u in m["evidence_units"]]),
                         json.dumps([r["chunk_id"] for r in record["retrieval"]["results"]]), record["latency_s"]])
    (directory / "per_question.csv").write_bytes(output.getvalue().encode())
    check(directory)
    print(json.dumps(summary, indent=2))


def check(directory):
    report = json.loads((directory / "report.json").read_bytes())
    for name, checksum in report["input_sha256"].items():
        if digest(ROOT / name) != checksum:
            raise ValueError(f"Frozen checkpoint input changed: {name}")
    if digest(directory / "queries.jsonl") != report["queries_sha256"]:
        raise ValueError("Query log changed")
    questions, protocol = validate(require_approved=True)
    rows = list(map(json.loads, (DATA / "chunks.jsonl").read_bytes().splitlines()))
    by_id = {row["chunk_id"]: row for row in rows}
    questions = {q["question_id"]: q for q in questions}
    records = list(map(json.loads, (directory / "queries.jsonl").read_bytes().splitlines()))
    if len(records) != 36 or len({(r["question_id"], r["retrieval"]["mode"]) for r in records}) != 36:
        raise ValueError("Expected 36 unique question/mode executions")
    for qid, question in questions.items():
        executions = {r["retrieval"]["mode"]: r for r in records if r["question_id"] == qid}
        if set(executions) != set(protocol["modes"]):
            raise ValueError("Incomplete mode coverage")
        base = executions["hybrid"]["retrieval"]
        allowed = {r["chunk_id"] for r in scope(rows, question["filters"]) if r["public_index_eligible"]}
        for mode, record in executions.items():
            result = record["retrieval"]
            assert result["query"] == question["question"] and result["filters"] == question["filters"]
            assert result["index_id"] == protocol["index_id"] and result["candidate_limit"] == 20
            assert result["hybrid_pool_ids"] == base["hybrid_pool_ids"]
            assert [r[0] for r in result["dense_candidates"]] == [r[0] for r in base["dense_candidates"]]
            assert result["bm25_candidates"] == base["bm25_candidates"]
            for branch in ("dense_candidates", "bm25_candidates"):
                assert all(key in allowed for key, _ in result[branch])
                assert rank(result[branch]) == result[branch]
            expected = result["dense_candidates"] if mode == "dense_only" else (
                [(r["chunk_id"], r["score"]) for r in result["reranked_candidates"]] if mode == "hybrid_rerank"
                else [(r["chunk_id"], r["score"]) for r in result["fusion"]])
            assert [r["chunk_id"] for r in result["results"]] == [key for key, _ in expected[:5]]
            assert len(result["results"]) == 5
            for position, returned in enumerate(result["results"], 1):
                assert returned["rank"] == position and returned["chunk_id"] in allowed
                assert all(returned[k] == value for k, value in by_id[returned["chunk_id"]].items())
            assert record["metrics"] == score(question, result["results"])
            assert record["latency_s"] >= 0
            if mode == "hybrid_rerank":
                assert result["reranker"] is not None
                assert {r["chunk_id"] for r in result["reranked_candidates"]} == set(result["hybrid_pool_ids"])
                assert rank(expected) == expected
    assert summarize(records, protocol["modes"]) == report["summary"]
    assert choose(report["summary"], protocol["modes"]) == report["selected_mode"]
    strategy = json.loads((directory / "selected_strategy.json").read_bytes())
    identity = strategy.pop("strategy_id")
    assert identity == hashlib.sha256(encoded(strategy)).hexdigest()
    assert strategy["report_sha256"] == digest(directory / "report.json")
    assert strategy["mode"] == report["selected_mode"] and strategy["index_id"] == protocol["index_id"]
    print("Offline consistency passed for 36 runs, source locators, scopes, evidence units, metrics and strategy.")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["run", "check"])
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    if args.command == "run":
        run(args.output)
    else:
        check(args.output)

"""Recompute the submitted client quantiles and check immutable gate bindings offline."""
import argparse
from collections import Counter
import csv
import hashlib
import json
import math
from pathlib import Path
import re
from statistics import fmean


HERE = Path(__file__).resolve().parent
ROOT = HERE.parents[2]


def sha256(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def check(condition, message):
    if not condition:
        raise ValueError(message)


def verify_quantiles(rows, field, observed):
    ordered = sorted(float(row[field]) for row in rows if row[field] != "")
    check(observed["measured"] == len(ordered) and observed["na"] == len(rows) - len(ordered),
          f"{field}: measured or missing count differs")
    for rank in (50, 99):
        expected = ordered[math.ceil(rank * len(ordered) / 100) - 1] if ordered else None
        check(observed[f"p{rank}_ms"] == expected, f"{field}: nearest-rank p{rank} differs")


def verify_clients(bundle, rows):
    workload_sha = sha256(ROOT / "evals/hw4/benchmark_workload.json")
    warm_means = {}
    for run, report in bundle["benchmark"].items():
        attempts = [row for row in rows if row["run"] == run]
        check(len(attempts) == len({row["request_id"] for row in attempts}) == 81, run)
        check(report["protocol"]["workload_sha256"] == workload_sha, "frozen workload changed")
        for phase in ("cold", "warm", "stress", "all"):
            group = report["groups"][phase]
            sample = [row for row in attempts if phase == "all" or row["phase"] == phase]
            check(len(sample) == group["attempted"], f"{run}/{phase}: attempt count")
            check(Counter(r["status"] for r in sample) == group["statuses"], "status counts")
            verify_quantiles(sample, "e2e_ms", group["latency"]["e2e_ms"])
            streams = [row for row in sample if row["route"] == "sse"]
            verify_quantiles(streams, "ttft_ms", group["latency"]["sse_ttft_ms"])
            check(all(not r["ttft_ms"] for r in sample if r["route"] != "sse" or r["status"] == "error"),
                  "TTFT requires a validated SSE result")
            if phase == "warm":
                check(len({r["query_id"] for r in sample}) == 20, "warm distinct questions")
                check(Counter(r["round"] for r in sample) == {"1": 20, "2": 20, "3": 20}, "warm schedule")
                warm_means[run] = fmean(float(r["e2e_ms"]) for r in sample)
        billing = report["cost"]
        check(billing["serving_external_usd_per_1000"] ==
              1000 * billing["serving_external_usd_total"] / len(attempts), "local external charge")
        if report["matched_traces"] == len(attempts):
            for field in ("input_tokens_measured", "output_tokens_measured", "retained_tokens_known"):
                check(sum(int(r[field]) for r in attempts) == billing["usage"][field], field)
    off, on = warm_means["step9_off"], warm_means["step9_on"]
    delta = 100 * (off - on) / off
    paired = bundle["paired_comparison"]
    check(math.isclose(delta, paired["groups"]["warm"]["delta_percent"]["mean_ms"], abs_tol=1e-6),
          "paired mean delta")
    check((delta >= 30) == paired["latency_target_met"], "30 percent target")


def verify_gates(bundle):
    policy_path = ROOT / "evals/hw2/policies/thresholds_v1.json"
    frozen = json.loads(policy_path.read_bytes())
    for arm in ("off", "on"):
        hw2 = bundle["native_hw2"][arm]
        check(hw2["thresholds_sha256"] == sha256(policy_path), "HW2 policy SHA")
        check(all(hw2["thresholds"][k] == frozen[k] for k in ("minimum", "maximum", "expected")),
              "HW2 thresholds")
        metrics = hw2["measured"]
        failed = {k for k, minimum in frozen["minimum"].items() if metrics[k] < minimum}
        failed.update(k for k, maximum in frozen["maximum"].items() if metrics[k] > maximum)
        check(failed == {bad["metric"] for bad in hw2["grade_failures"]} and hw2["exit_code"] == 1,
              "HW2 failed metrics")
        check(len(hw2["per_case"]) == metrics["scored_records"] == 20, "HW2 denominator")
        hw3 = bundle["native_hw3"][arm]
        for name, digest in hw3["protocol_files_sha256"].items():
            if name.startswith("evals/hw3/") or name == "hw3/uv.lock":
                path = ROOT / name
                if name == "evals/hw3/live_run.py":
                    # This tracked runner snapshot predates the default-model migration.
                    path = ROOT / "evals/hw3/runs/20261207T205400Z_paid_4f56a92a/source_snapshot" / name
                check(sha256(path) == digest, f"HW3 frozen file {name}")
        check(hw3["aggregate_hw3_threshold"] is None and hw3["gate_exit"] == 1, "HW3 gate")
        check(len(hw3["runs"]) == 2 and hw3["completed"] == 58, "HW3 denominator")
        for repeat in hw3["runs"]:
            for scorer in ("v1", "v2"):
                failures = repeat[f"failed_cases_{scorer}"]
                check(repeat[f"{scorer}_passed"] + len(failures) == 29,
                      "HW3 per-case verdicts")
                check(all(re.fullmatch(r"[a-z0-9_:]+", code)
                          for reasons in failures.values() for code in reasons), "unsafe HW3 reason")
        gateway = bundle["gateway"][arm]
        cases = [r for repeat in gateway["cases_by_repeat"].values() for r in repeat]
        check(len(cases) == gateway["attempted_cases"] == 38 and gateway["exit_code"] == 1,
              "gateway denominator or exit code")
        check(sum(r["passed"] for r in cases) == gateway["passed_cases"], "gateway pass count")
        check(all(re.fullmatch(r"[a-z0-9_:]+", reason) for row in cases
                  for result in row.get("versions", {}).values() for reason in result["failures"]),
              "unsafe gateway reason")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--archives-root", type=Path, help="also hash all 44 original inputs from an archival checkout")
    args = parser.parse_args()
    bundle = json.loads((HERE / "benchmark_gates.json").read_bytes())
    requests = HERE / "benchmark_requests.csv"
    check(sha256(requests) == bundle["per_request_csv_sha256"], "per-request CSV SHA")
    with requests.open(encoding="utf-8", newline="") as stream:
        rows = list(csv.DictReader(stream))
    verify_clients(bundle, rows)
    verify_gates(bundle)
    if args.archives_root is not None:
        for name, digest in bundle["archived_source_sha256"].items():
            check(sha256(args.archives_root / name) == digest, f"original input digest: {name}")
        print(f"Matched {len(bundle['archived_source_sha256'])} original archive inputs.")
    print(f"Verified {len(rows)} historical attempts, quantiles, paired latency delta and frozen gate evidence.")


if __name__ == "__main__":
    main()

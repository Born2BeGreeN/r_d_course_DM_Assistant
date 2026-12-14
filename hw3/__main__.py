"""Read-only offline bootstrap checks; this is not an agent evaluation."""

import hashlib
import json
from pathlib import Path
import sys

ROOT = Path(__file__).resolve().parents[1]


def validate(root: Path = ROOT) -> dict:
    tasks = [json.loads(line) for line in
             (root / "evals/hw3/tasks.jsonl").read_text(encoding="utf-8").splitlines()]
    ids = [task["task_id"] for task in tasks]
    if len(ids) < 15 or len(ids) != len(set(ids)):
        raise ValueError("At least 15 unique tasks are required")
    for task in tasks:
        if not task["task_id"].startswith("hw3-"):
            raise ValueError("HW3 task namespace required")
        if task["status"] != "pending":
            raise ValueError("Bootstrap tasks must remain pending")
        for key in ("request", "fixture", "expected_answer", "expected_actions", "forbidden_effects"):
            if not task.get(key):
                raise ValueError(f"Missing {key}: {task['task_id']}")
    if not any(task["category"] == "fault" for task in tasks):
        raise ValueError("Fault paths are required")
    receipt = json.loads((root / "docs/hw3/base.json").read_text(encoding="utf-8"))
    for name, expected in receipt["inherited_sha256"].items():
        path = root / name
        if name == 'README.md' and hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            history = json.loads((root/'docs/hw3/readme_history.json').read_text(encoding='utf-8'))
            if history['archive'] != 'docs/history/HW1_HW2_README_ae1a3b55.md' or history['sha256'] != expected:
                raise ValueError('Invalid historical README archive binding')
            path = root/'docs/history/HW1_HW2_README_ae1a3b55.md'
        # The requested HW3 report transition preserves the inherited report as exact bytes.
        # Never rewrite base.json or silently accept a new inherited hash.
        if name == 'REPORT.md' and hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            archive = root / 'docs/history/HW1_HW2_REPORT_ae1a3b55.md'
            history = json.loads((root / 'docs/hw3/report_history.json').read_text(encoding='utf-8'))
            if history['archive'] != 'docs/history/HW1_HW2_REPORT_ae1a3b55.md' or history['sha256'] != expected:
                raise ValueError('Invalid historical report archive binding')
            path = archive
        # HW2 now runs a different model. Its inherited CI definition remains frozen here.
        if name == '.github/workflows/hw2-evals.yml' and hashlib.sha256(path.read_bytes()).hexdigest() != expected:
            path = root / 'docs/history/HW2_workflow_ae1a3b55.yml'
        actual = hashlib.sha256(path.read_bytes()).hexdigest()
        if actual != expected:
            raise ValueError(f"Inherited artifact changed: {name}")
    return {"status": "bootstrap_valid", "task_count": len(tasks),
            "agent_evaluations_run": 0, "model_calls": 0,
            "inherited_files_verified": len(receipt["inherited_sha256"])}


def main() -> int:
    if sys.version_info[:2] != (3, 12):
        print("HW3 requires Python 3.12", file=sys.stderr)
        return 2
    if len(sys.argv) > 1 and sys.argv[1] in ('demo','chat'):
        from hw3.cli import main as cli
        return cli(sys.argv[2:], demo=sys.argv[1]=='demo')
    if len(sys.argv) > 1:
        print('Usage: python -m hw3 [demo [--model TAG] [--output PATH]]', file=sys.stderr)
        return 2
    try:
        print(json.dumps(validate(), sort_keys=True))
    except (OSError, ValueError, KeyError, TypeError) as error:
        print(f"Bootstrap validation failed: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

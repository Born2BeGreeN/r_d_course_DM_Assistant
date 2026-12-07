import json
from pathlib import Path
import socket
import tempfile
import unittest
from unittest.mock import patch

from hw3.__main__ import ROOT, validate


class BootstrapTests(unittest.TestCase):
    def test_real_bootstrap_without_network(self):
        with patch.object(socket, "socket", side_effect=AssertionError("Network forbidden")):
            result = validate()
        self.assertEqual(result["task_count"], 18)
        self.assertEqual(result["model_calls"], 0)
        self.assertEqual(result["agent_evaluations_run"], 0)

    def test_duplicate_task_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            target = root / "evals/hw3/tasks.jsonl"
            target.parent.mkdir(parents=True)
            lines = (ROOT / "evals/hw3/tasks.jsonl").read_text(encoding="utf-8").splitlines()
            target.write_text("\n".join(lines + [lines[0]]), encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "unique tasks"):
                validate(root)

    def test_inherited_artifact_tampering_is_rejected(self):
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            for name in ("evals/hw3/tasks.jsonl", "docs/hw3/base.json"):
                target = root / name
                target.parent.mkdir(parents=True, exist_ok=True)
                target.write_bytes((ROOT / name).read_bytes())
            receipt_path = root / "docs/hw3/base.json"
            receipt = json.loads(receipt_path.read_text(encoding="utf-8"))
            receipt["inherited_sha256"] = {"uv.lock": receipt["inherited_sha256"]["uv.lock"]}
            receipt_path.write_text(json.dumps(receipt), encoding="utf-8")
            (root / "uv.lock").write_text("tampered", encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "Inherited artifact changed: uv.lock"):
                validate(root)


if __name__ == "__main__":
    unittest.main()

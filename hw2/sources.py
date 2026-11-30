"""Fetch pinned public sources and report corpus coverage from verified bytes."""

import argparse
from collections import Counter
import hashlib
import json
from pathlib import Path
import subprocess
import sys
from tempfile import NamedTemporaryFile
from urllib.request import urlopen


ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/hw2"


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def download(row, path):
    url = row["source_url"]
    if not url.startswith("https://trilemma.com/blog/adventures/"):
        raise ValueError(f"Unexpected publisher URL for {row['document_id']}")
    path.parent.mkdir(parents=True, exist_ok=True)
    with urlopen(url, timeout=90) as response:
        raw = response.read()
    if hashlib.sha256(raw).hexdigest() != row["raw_sha256"]:
        raise ValueError(f"Publisher bytes differ for {row['document_id']}")
    with NamedTemporaryFile(dir=path.parent, delete=False) as temp:
        temp.write(raw)
    Path(temp.name).replace(path)


def coverage(rows, fetch=False):
    candidates = Counter()
    formats = Counter()
    blockers = Counter()
    ids, hashes = set(), set()
    duplicate_ids = duplicate_bytes = 0
    missing = []
    for row in rows:
        kind = row["source_type"]
        candidates[kind] += 1
        status = row["publication_status"]
        if status != "approved":
            blockers[status] += 1
            continue
        path = (ROOT / row["locator"]).resolve()
        if not path.is_relative_to(DATA.resolve()):
            raise ValueError("Approved file must be under data/hw2")
        if not path.exists() and fetch and row["reproduction"] == "publisher_download":
            download(row, path)
        if not path.is_file() or digest(path) != row["raw_sha256"]:
            missing.append(row["document_id"])
            continue
        same_id = row["document_id"] in ids
        same_hash = row["raw_sha256"] in hashes
        duplicate_ids += same_id
        duplicate_bytes += same_hash
        ids.add(row["document_id"])
        hashes.add(row["raw_sha256"])
        if not (same_id or same_hash):
            formats[kind] += 1
    count = formats.total()
    return {
        "inventory_by_format": candidates,
        "inventory_unique_ids": len({row["document_id"] for row in rows}),
        "inventory_unique_hashes": len({row["raw_sha256"] for row in rows}),
        "linked_hw1_texts_excluded_from_count": sum("hw1_input" in row for row in rows),
        "public_verified_by_format": formats,
        "public_unique_documents": count,
        "public_duplicate_ids": duplicate_ids,
        "public_duplicate_hashes": duplicate_bytes,
        "excluded_by_status": blockers,
        "missing_or_changed_public_inputs": missing,
        "course_data_gate": "complete" if count >= 30 and len(formats) >= 2 and not missing else "pending",
    }


def audit_hw1(rows):
    descriptor = json.loads((ROOT / "data/active_dataset.json").read_bytes())
    manifest = ROOT / descriptor["manifest_path"]
    if digest(manifest) != descriptor["manifest_sha256"]:
        raise ValueError("HW1 manifest hash mismatch")
    inputs = [json.loads(line) for line in manifest.read_bytes().splitlines()]
    inventory = json.loads((ROOT / "data/preparation_inventory.json").read_bytes())
    index = subprocess.check_output(["git", "ls-files", "-s", "-z", "--", "*.pdf"], cwd=ROOT)
    paths_by_blob = {}
    for entry in index.decode().split("\0"):
        if entry:
            metadata, name = entry.split("\t", 1)
            paths_by_blob.setdefault(metadata.split()[1], []).append(name)
    selected = {r["document_id"]: r for r in rows if "hw1_input" in r}
    if {r["document_id"] for r in inputs} != selected.keys():
        raise ValueError("Selected HW1 document IDs changed")
    for item in inventory["documents"]:
        path = ROOT / "data/raw" / item["pdf_filename"]
        if digest(path) != item["pdf_sha256"]:
            raise ValueError(f"Preparation hash mismatch for {path.name}")
    for item in inputs:
        row = selected[item["document_id"]]
        pdf = (ROOT / row["locator"]).read_bytes()
        blob = hashlib.sha1(b"blob " + str(len(pdf)).encode() + b"\0" + pdf).hexdigest()
        text = row["hw1_input"]
        if not (hashlib.sha256(pdf).hexdigest() == row["raw_sha256"] == item["pdf_sha256"]
                and paths_by_blob.get(blob, []) == row["git_index_byte_matches"]
                and text["locator"] == item["text_path"]
                and digest(ROOT / text["locator"]) == text["raw_sha256"] == item["text_sha256"]):
            raise ValueError(f"HW1 source evidence changed for {row['document_id']}")
    return {
        "verified_preparation_pdfs": len(inventory["documents"]),
        "git_index_pdf_paths": sum(map(len, paths_by_blob.values())),
        "verified_selected_originals": len(selected),
        "selected_with_identical_git_blob": sum(bool(r["git_index_byte_matches"]) for r in selected.values()),
        "verified_selected_texts": len(inputs),
    }


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true", help="Download missing approved publisher files")
    parser.add_argument("--require-gate", action="store_true", help="Exit 1 if the course data gate is pending")
    parser.add_argument("--audit-hw1", action="store_true", help="Also verify local HW1 evidence against the Git index")
    args = parser.parse_args()
    rows = [json.loads(line) for line in (DATA / "sources.jsonl").read_bytes().splitlines()]
    report = coverage(rows, args.fetch)
    if args.audit_hw1:
        report["local_hw1_audit"] = audit_hw1(rows)
    print(json.dumps(report, indent=2))
    return int(bool(report["missing_or_changed_public_inputs"]) or
               (args.require_gate and report["course_data_gate"] != "complete"))


if __name__ == "__main__":
    sys.exit(main())

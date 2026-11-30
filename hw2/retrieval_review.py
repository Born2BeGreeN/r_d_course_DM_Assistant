"""Prepare and validate source-grounded development labels without search outputs."""

import argparse
from datetime import date
import hashlib
import json
from pathlib import Path

from hw2.retrieval import DATA, ROOT, digest, encoded, fingerprint, scope

DIRECTORY = ROOT / "evals/hw2/retrieval"


def load_json(name):
    return json.loads((DIRECTORY / name).read_bytes())


def evidence(doc, chunks, start_text, end_text):
    text = doc["normalized_text"]
    if text.count(start_text) != 1:
        raise ValueError(f"Ambiguous evidence start {start_text}")
    start = text.index(start_text)
    end = text.index(end_text, start) + len(end_text)
    alternatives = sorted(c["chunk_id"] for c in chunks if c["document_id"] == doc["document_id"]
                          and c["start"] <= start and c["end"] >= end)
    if not alternatives:
        raise ValueError(f"No chunk contains evidence {start_text}")
    blocks = [b for b in doc["blocks"] if b["start"] < end and b["end"] > start]
    return dict(document_id=doc["document_id"], locator=doc["locator"],
                title=doc["title"], raw_sha256=doc["raw_sha256"], start=start, end=end,
                quote=text[start:end], pages=sorted({b["page"] for b in blocks if b["page"] is not None}),
                sections=list(dict.fromkeys(b["section"] for b in blocks)),
                anchors=list(dict.fromkeys(b["anchor"] for b in blocks if b["anchor"])),
                alternative_chunk_ids=alternatives)


def prepare():
    docs = {d["document_id"]: d for d in map(json.loads, (DATA / "manifest.jsonl").read_bytes().splitlines())}
    chunks = list(map(json.loads, (DATA / "chunks.jsonl").read_bytes().splitlines()))
    questions = []
    for proposal in load_json("proposals.json"):
        doc = docs[proposal["document"]]
        filters = {"document_id": doc["document_id"], "version": doc["version"]} if proposal["scoped"] else {}
        questions.append(dict(
            question_id=proposal["id"], split="development", question=proposal["question"], filters=filters,
            evidence_rule="all_required_groups_any_alternative_within_group",
            required_evidence=[evidence(doc, chunks, *span) for span in proposal["spans"]],
            close_distractors=[evidence(doc, chunks, *span) for span in proposal["distractors"]]))
    raw = b"".join(encoded(q) + b"\n" for q in questions)
    protocol = dict(
        split="development", top_k=5, branch_candidates=20, rerank_pool=20,
        modes=["dense_only", "hybrid", "hybrid_rerank"],
        tie_rule="score rounded to 10 decimals descending, chunk_id ascending",
        index_id=fingerprint()[0],
        chunks_sha256=digest(DATA / "chunks.jsonl"), manifest_sha256=digest(DATA / "manifest.jsonl"),
        proposals_sha256=digest(DIRECTORY / "proposals.json"),
        questions_sha256=hashlib.sha256(raw).hexdigest(),
        reranker_code_sha256=digest(ROOT / "hw2/reranker.py"))
    reviews = [dict(question_id=q["question_id"], status="pending", reviewer=None, reviewed_on=None,
                    label_sha256=hashlib.sha256(encoded(q)).hexdigest(), notes="") for q in questions]
    worksheet = [
        "# Перегляд пошукових питань HW2",
        "",
        "Усі 12 еталонів запропоновані й очікують ручного перегляду. Це development-набір.",
        "Для кожного питання перевірте цитати в оригінальному PDF або HTML, scope та достатність усіх фактів.",
        "Кожна група required_evidence потрібна для відповіді. Усередині групи достатньо одного alternative_chunk_id.",
        "Фрагменти close_distractors допомагають перевірити близькі помилки. Їхні чанки можуть також містити правильний факт.",
        "У reviews.json змініть status на approved або rejected, заповніть reviewer і reviewed_on у форматі YYYY-MM-DD.",
        "У notes зазначте виправлення. label_sha256 зберігає зв’язок зі змістом переглянутого питання.",
        "Після перевірки виконайте uv run --project hw2 --locked python -m hw2.retrieval_review validate --require-approved.",
        "",
    ]
    for q in questions:
        worksheet.extend([f"## {q['question_id']}", "", q["question"], "",
                          f"Scope — {json.dumps(q['filters'], ensure_ascii=False)}", ""])
        for i, span in enumerate(q["required_evidence"], 1):
            location = f"PDF {span['pages']}" if span["pages"] else f"HTML #{', #'.join(span['anchors'])}"
            worksheet.extend([f"Факт {i} — {span['title']} · {' / '.join(span['sections'])} · {location}",
                              f"Джерело — {span['locator']}, offsets [{span['start']}, {span['end']}).",
                              "", f"> {span['quote']}", "",
                              "Альтернативні чанки — " + ", ".join(span["alternative_chunk_ids"]), ""])
        worksheet.extend(["Близький відволікальний фрагмент", "",
                          "> " + q["close_distractors"][0]["quote"], ""])
    outputs = {"questions.jsonl": raw, "protocol.json": encoded(protocol) + b"\n",
               "reviews.json": encoded(reviews) + b"\n",
               "WORKSHEET.md": ("\n".join(worksheet) + "\n").encode()}
    if any((DIRECTORY / name).exists() for name in outputs):
        raise FileExistsError("Review artifacts already exist; preserve manual review and create a new revision.")
    for name, data in outputs.items():
        (DIRECTORY / name).write_bytes(data)


def validate(require_approved=False):
    protocol = load_json("protocol.json")
    checks = [(DATA / "chunks.jsonl", "chunks_sha256"), (DATA / "manifest.jsonl", "manifest_sha256"),
              (DIRECTORY / "questions.jsonl", "questions_sha256"),
              (DIRECTORY / "proposals.json", "proposals_sha256"), (ROOT / "hw2/reranker.py", "reranker_code_sha256")]
    for path, key in checks:
        if digest(path) != protocol[key]:
            raise ValueError(f"Frozen file changed: {path}")
    if protocol["index_id"] != fingerprint()[0]:
        raise ValueError("Index configuration changed")
    if (protocol["top_k"], protocol["branch_candidates"], protocol["rerank_pool"]) != (5, 20, 20):
        raise ValueError("Comparison settings changed")
    if protocol["modes"] != ["dense_only", "hybrid", "hybrid_rerank"] or protocol["tie_rule"] != (
            "score rounded to 10 decimals descending, chunk_id ascending"):
        raise ValueError("Comparison modes or tie policy changed")
    questions = list(map(json.loads, (DIRECTORY / "questions.jsonl").read_bytes().splitlines()))
    reviews = load_json("reviews.json")
    docs = {d["document_id"]: d for d in map(json.loads, (DATA / "manifest.jsonl").read_bytes().splitlines())}
    chunks = list(map(json.loads, (DATA / "chunks.jsonl").read_bytes().splitlines()))
    ids = {q["question_id"] for q in questions}
    if len(questions) != 12 or len(ids) != 12 or len(reviews) != 12 or {r["question_id"] for r in reviews} != ids:
        raise ValueError("Expected 12 unique questions and review records")
    review_map = {r["question_id"]: r for r in reviews}
    for q in questions:
        if q["split"] != "development" or not q["required_evidence"]:
            raise ValueError("Invalid development label")
        allowed = {c["chunk_id"] for c in scope(chunks, q["filters"])}
        for span in q["required_evidence"] + q["close_distractors"]:
            doc = docs[span["document_id"]]
            if digest(ROOT / doc["locator"]) != span["raw_sha256"]:
                raise ValueError("Original source hash mismatch")
            if doc["normalized_text"][span["start"]:span["end"]] != span["quote"]:
                raise ValueError("Evidence round-trip failed")
            expected = sorted(c["chunk_id"] for c in chunks if c["document_id"] == span["document_id"]
                              and c["start"] <= span["start"] and c["end"] >= span["end"])
            if not expected or expected != span["alternative_chunk_ids"] or not set(expected) <= allowed:
                raise ValueError("Evidence alternatives or scope mismatch")
        review = review_map[q["question_id"]]
        if review["label_sha256"] != hashlib.sha256(encoded(q)).hexdigest():
            raise ValueError("Review attached to a different label")
        if review["status"] not in ("pending", "approved", "rejected"):
            raise ValueError("Invalid review status")
        if review["status"] != "pending":
            if not isinstance(review["reviewer"], str) or not review["reviewer"].strip():
                raise ValueError("Reviewer required")
            date.fromisoformat(review["reviewed_on"])
    pending = sum(r["status"] != "approved" for r in reviews)
    print(json.dumps(dict(questions=12, source_spans_verified=True, awaiting_approval=pending)))
    if require_approved and pending:
        raise ValueError("Human review pending or rejected")
    return questions, protocol


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=["prepare", "validate"])
    parser.add_argument("--require-approved", action="store_true")
    args = parser.parse_args()
    if args.command == "prepare":
        prepare()
    validate(args.require_approved)

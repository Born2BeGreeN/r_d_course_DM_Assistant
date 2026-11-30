"""CPU E5 retrieval with persistent Qdrant, BM25, and scoped reciprocal rank fusion."""

import argparse
from collections import Counter
import hashlib
import importlib.metadata
import json
import math
from pathlib import Path
import re
import tempfile
import unicodedata
from urllib.request import urlopen
import uuid

import numpy as np
import onnxruntime as ort
from qdrant_client import QdrantClient, models
from tokenizers import Tokenizer

ROOT = Path(__file__).resolve().parents[1]
DATA = ROOT / "data/hw2"
MODEL = {
    "name": "intfloat/multilingual-e5-small",
    "revision": "614241f622f53c4eeff9890bdc4f31cfecc418b3",
    "file": "onnx/model_qint8_avx512_vnni.onnx",
    "sha256": "dd476dd0c2514e9b9be83aeb3853fac0763e0bdf4a71645407587d77c48a2d88",
    "pooling": "attention_mask_mean_then_l2",
    "query_prefix": "query: ",
    "passage_prefix": "passage: ",
    "max_tokens": 512,
    "execution_provider": "CPUExecutionProvider",
}
FIELDS = ("document_id", "adventure_group", "source_type", "version")


def digest(path):
    with path.open("rb") as stream:
        return hashlib.file_digest(stream, "sha256").hexdigest()


def encoded(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True).encode("utf-8")


def tokens(text):
    return re.findall(r"[^\W_]+(?:['’\-][^\W_]+)*", unicodedata.normalize("NFC", text).casefold())


def fingerprint():
    evidence = {
        "model": MODEL,
        "files": {name: digest(ROOT / name) for name in (
            "data/hw2/chunks.jsonl", "data/hw2/manifest.jsonl",
            "data/hw2/tokenizer/lock.json", "hw2/uv.lock", "hw2/retrieval.py")},
        "packages": {name: importlib.metadata.version(name)
                     for name in ("onnxruntime", "numpy", "qdrant-client", "tokenizers")},
        "bm25": {"k1": 1.5, "b": .75, "idf": "log(1+(N-df+0.5)/(df+0.5))"},
        "rrf_k": 60,
    }
    return hashlib.sha256(encoded(evidence)).hexdigest(), evidence


class Encoder:
    def __init__(self, fetch=False):
        path = DATA / "models" / MODEL["sha256"] / "model.onnx"
        if not path.exists() and fetch:
            path.parent.mkdir(parents=True, exist_ok=True)
            url = f"https://huggingface.co/{MODEL['name']}/resolve/{MODEL['revision']}/{MODEL['file']}"
            with urlopen(url, timeout=180) as response, tempfile.NamedTemporaryFile(
                    dir=path.parent, delete=False) as output:
                while data := response.read(1024 * 1024):
                    output.write(data)
                temporary = Path(output.name)
            if digest(temporary) != MODEL["sha256"]:
                raise ValueError("Downloaded model checksum mismatch")
            temporary.replace(path)
        if not path.exists():
            raise FileNotFoundError("E5 ONNX weights missing. Run build --fetch-model.")
        if digest(path) != MODEL["sha256"]:
            raise ValueError("Model checksum mismatch")
        lock = json.loads((DATA / "tokenizer/lock.json").read_bytes())
        if lock["revision"] != MODEL["revision"]:
            raise ValueError("Tokenizer revision differs")
        if digest(DATA / "tokenizer/tokenizer.json") != lock["sha256"]["tokenizer.json"]:
            raise ValueError("Tokenizer checksum mismatch")
        self.tokenizer = Tokenizer.from_file(str(DATA / "tokenizer/tokenizer.json"))
        self.tokenizer.no_truncation()
        self.tokenizer.no_padding()
        options = ort.SessionOptions()
        options.intra_op_num_threads = 4
        options.inter_op_num_threads = 1
        self.session = ort.InferenceSession(str(path), sess_options=options,
                                            providers=["CPUExecutionProvider"])

    def encode(self, texts, prefix):
        items = self.tokenizer.encode_batch([prefix + text for text in texts])
        if any(len(item.ids) > MODEL["max_tokens"] for item in items):
            raise ValueError("Embedding input exceeds 512 tokens including prefix and special tokens")
        width = max(len(item.ids) for item in items)
        ids = np.full((len(items), width), self.tokenizer.token_to_id("<pad>"), dtype=np.int64)
        mask = np.zeros_like(ids)
        for i, item in enumerate(items):
            ids[i, :len(item.ids)] = item.ids
            mask[i, :len(item.ids)] = 1
        inputs = {"input_ids": ids, "attention_mask": mask, "token_type_ids": np.zeros_like(ids)}
        values = self.session.run(None, {i.name: inputs[i.name] for i in self.session.get_inputs()})[0]
        if values.ndim != 3:
            raise ValueError("Expected last_hidden_state from pinned ONNX model")
        pooled = (values * mask[..., None]).sum(axis=1) / mask.sum(axis=1)[:, None]
        vectors = pooled / np.linalg.norm(pooled, axis=1, keepdims=True)
        if not np.isfinite(vectors).all():
            raise ValueError("Non-finite embeddings")
        return vectors.astype(np.float32)


def corpus():
    manifest = {(r["document_id"], r.get("version"), r["raw_sha256"]): r for r in
                map(json.loads, (DATA / "manifest.jsonl").read_bytes().splitlines())}
    rows = list(map(json.loads, (DATA / "chunks.jsonl").read_bytes().splitlines()))
    selected = []
    for row in rows:
        doc = manifest[(row["document_id"], row.get("version"), row["raw_sha256"])]
        if not row["public_index_eligible"]:
            continue
        if (not doc["public_index_eligible"] or row["raw_sha256"] != doc["raw_sha256"]
                or row["normalized_sha256"] != doc["normalized_sha256"]
                or row["text"] != doc["normalized_text"][row["start"]:row["end"]]
                or hashlib.sha256(doc["normalized_text"].encode()).hexdigest() != doc["normalized_sha256"]):
            raise ValueError("Frozen citation or hash mismatch")
        selected.append(row)
    if not selected or len({r["chunk_id"] for r in selected}) != len(selected):
        raise ValueError("Empty corpus or duplicate chunk IDs")
    return sorted(selected, key=lambda r: r["chunk_id"])


def build(fetch=False):
    identity, evidence = fingerprint()
    destination = DATA / "indexes" / identity
    if (destination / "ready.json").exists():
        return json.loads((destination / "ready.json").read_bytes())
    encoder = Encoder(fetch)
    rows = corpus()
    # Validate the entire corpus before creating any points.
    for row in rows:
        if len(encoder.tokenizer.encode("passage: " + row["text"]).ids) > MODEL["max_tokens"]:
            raise ValueError(f"Over-limit chunk {row['chunk_id']}")
    destination.parent.mkdir(parents=True, exist_ok=True)
    stage = Path(tempfile.mkdtemp(prefix="building-", dir=destination.parent))
    client = QdrantClient(path=str(stage / "qdrant"))
    try:
        client.create_collection("chunks", vectors_config=models.VectorParams(size=384, distance=models.Distance.COSINE))
        for start in range(0, len(rows), 16):
            batch = rows[start:start + 16]
            vectors = encoder.encode([r["text"] for r in batch], "passage: ")
            client.upsert("chunks", points=[
                models.PointStruct(id=str(uuid.uuid5(uuid.NAMESPACE_URL, r["chunk_id"])),
                                   vector=v.tolist(), payload=r) for r, v in zip(batch, vectors)])
        if client.count("chunks", exact=True).count != len(rows):
            raise ValueError("Incomplete vector index")
    finally:
        client.close()
    terms = {r["chunk_id"]: dict(Counter(tokens(r["text"]))) for r in rows}
    lexical = {"documents": rows, "terms": terms}
    (stage / "bm25.json").write_bytes(encoded(lexical))
    evidence.update(index_id=identity, chunks=len(rows), dimensions=384,
                    lexical_sha256=digest(stage / "bm25.json"))
    (stage / "ready.json").write_bytes(encoded(evidence))
    # Publish a complete generation only. Interrupted staging directories are ignored.
    stage.rename(destination)
    return evidence


def scope(rows, filters):
    if set(filters) - set(FIELDS):
        raise ValueError("Unknown filter")
    matched = [r for r in rows if all(r.get(k) == v for k, v in filters.items())]
    versions = {}
    for row in matched:
        versions.setdefault(row["document_id"], set()).add((row.get("version"), row["raw_sha256"]))
    for document_id, values in versions.items():
        if len(values) <= 1:
            continue
        editions = {v for v, _ in values}
        if "version" in filters or len(editions) != len(values):
            raise ValueError("Conflicting document editions/bytes in scope; select an exact version or correct corpus metadata.")
        candidates = [r for r in matched if r["document_id"] == document_id]
        current = {r.get("version") for r in candidates if r.get("revision_status") == "current"}
        if len(current) != 1:
            raise ValueError("Conflicting document editions: no unique explicit current revision. Select an exact version.")
        selected = next(iter(current))
        # Every discarded edition must be explicitly superseded by this current
        # edition. No filename/date sorting, and no scope widening.
        active = [r for r in candidates if r.get("version") == selected]
        obsolete = [r for r in candidates if r.get("version") != selected]
        if any(r.get("revision_status") != "current" for r in active) or any(
            r.get("revision_status") != "superseded" or r.get("superseded_by") != selected
            or not all(a.get("supersedes") == r.get("version") for a in active)
            for r in obsolete):
            raise ValueError("Conflicting document editions: incomplete explicit supersession relationship")
        matched = [r for r in matched if r["document_id"] != document_id or r.get("version") == selected]
    return matched


def rank(scores):
    return sorted(scores, key=lambda item: (-round(item[1], 10), item[0]))


def bm25(lexical, ids, query):
    terms = lexical["terms"]
    lengths = {key: sum(tf.values()) for key, tf in terms.items()}
    average = sum(lengths.values()) / len(lengths)
    scores = []
    for key in ids:
        score = 0.0
        for term in sorted(set(tokens(query))):
            frequency = terms[key].get(term, 0)
            df = sum(term in tf for tf in terms.values())
            idf = math.log1p((len(terms) - df + .5) / (df + .5))
            score += idf * frequency * 2.5 / (frequency + 1.5 * (.25 + .75 * lengths[key] / average))
        if score > 0:
            scores.append((key, score))
    return rank(scores)


class Search:
    def __init__(self):
        self.identity, _ = fingerprint()
        directory = DATA / "indexes" / self.identity
        self.evidence = json.loads((directory / "ready.json").read_bytes())
        if digest(directory / "bm25.json") != self.evidence["lexical_sha256"]:
            raise ValueError("Lexical index checksum mismatch")
        self.lexical = json.loads((directory / "bm25.json").read_bytes())
        self.encoder = Encoder()
        self.client = QdrantClient(path=str(directory / "qdrant"))
        self.reranker = None

    def close(self):
        self.client.close()

    def query(self, text, filters=None, mode="hybrid", top_k=5, candidates=20):
        if mode == "dense":
            mode = "dense_only"
        if not text.strip() or mode not in ("dense_only", "hybrid", "hybrid_rerank") or not 1 <= top_k <= candidates:
            raise ValueError("Require nonempty query and 1 <= top_k <= candidates")
        filters = filters or {}
        rows = scope(self.lexical["documents"], filters)
        by_id = {r["chunk_id"]: r for r in rows}
        dense, lexical = [], []
        if rows:
            vector = self.encoder.encode([text], "query: ")[0]
            restriction = models.Filter(must=[models.FieldCondition(
                key="chunk_id", match=models.MatchAny(any=list(by_id)))])
            # Score all eligible points, so ties at the candidate cutoff are deterministic.
            points = self.client.query_points("chunks", query=vector.tolist(), query_filter=restriction,
                                               limit=len(rows), with_payload=True).points
            dense = rank([(p.payload["chunk_id"], p.score) for p in points])[:candidates]
            lexical = bm25(self.lexical, by_id, text)[:candidates]
        dense_ranks = {key: i for i, (key, _) in enumerate(dense, 1)}
        lexical_ranks = {key: i for i, (key, _) in enumerate(lexical, 1)}
        fusion = Counter()
        for branch in (dense_ranks, lexical_ranks):
            for key, position in branch.items():
                fusion[key] += 1 / (60 + position)
        fused = rank(list(fusion.items()))
        pool = fused[:candidates]
        fusion_ranks = {key: i for i, (key, _) in enumerate(fused, 1)}
        reranked, reranker_metadata = [], None
        if mode == "hybrid_rerank" and pool:
            from hw2.reranker import MODEL as RERANKER_MODEL, Reranker
            if self.reranker is None:
                self.reranker = Reranker()
            scores, lengths = self.reranker.score(text, [by_id[key]["text"] for key, _ in pool])
            reranked = rank([(key, score) for (key, _), score in zip(pool, scores)])
            reranker_metadata = dict(RERANKER_MODEL, pair_tokens=lengths,
                                     code_sha256=digest(ROOT / "hw2/reranker.py"))
        ranking = dense if mode == "dense_only" else (reranked if mode == "hybrid_rerank" else pool)
        selected = ranking[:top_k]
        results = []
        for position, (key, score) in enumerate(selected, 1):
            row = by_id[key]
            results.append(dict(rank=position, score=score, dense_rank=dense_ranks.get(key),
                                bm25_rank=lexical_ranks.get(key), before_rerank_rank=fusion_ranks.get(key),
                                after_rerank_rank=position if mode == "hybrid_rerank" else None, **row))
        return dict(query=text, filters=filters, mode=mode, index_id=self.identity, eligible_chunks=len(rows),
                    candidate_limit=candidates, dense_candidates=dense, bm25_candidates=lexical,
                    hybrid_pool_ids=[key for key, _ in pool], reranker=reranker_metadata,
                    reranked_candidates=[dict(chunk_id=key, score=score, before_rank=fusion_ranks[key],
                                              after_rank=i) for i, (key, score) in enumerate(reranked, 1)],
                    fusion=[dict(chunk_id=key, fusion_rank=i, score=score,
                                 dense_rank=dense_ranks.get(key), bm25_rank=lexical_ranks.get(key))
                            for i, (key, score) in enumerate(fused, 1)], results=results)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    builder = commands.add_parser("build")
    builder.add_argument("--fetch-model", action="store_true")
    query = commands.add_parser("query")
    query.add_argument("text")
    query.add_argument("--mode", choices=["dense", "dense_only", "hybrid", "hybrid_rerank"], default="hybrid")
    query.add_argument("--top-k", type=int, default=5)
    query.add_argument("--candidates", type=int, default=20)
    query.add_argument("--output", type=Path)
    for field in FIELDS:
        query.add_argument("--" + field.replace("_", "-"))
    args = parser.parse_args()
    if args.command == "build":
        print(json.dumps(build(args.fetch_model), indent=2))
        return
    search = Search()
    try:
        filters = {field: getattr(args, field) for field in FIELDS if getattr(args, field) is not None}
        report = search.query(args.text, filters, args.mode, args.top_k, args.candidates)
        if args.output:
            args.output.parent.mkdir(parents=True, exist_ok=True)
            with args.output.open("xb") as stream:
                stream.write(encoded(report) + b"\n")
        print(json.dumps(report, ensure_ascii=False, indent=2))
    finally:
        search.close()


if __name__ == "__main__":
    main()

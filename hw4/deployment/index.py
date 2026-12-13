"""Initialize and verify the public index inside the locked HW2 interpreter."""
import hashlib
import json
from pathlib import Path
import struct
import tempfile
import uuid

from hw2 import retrieval
from hw4.deployment.assets import CORPUS_SHA, DATA, digest, verify

SEAL = "hw4-index-sha256.json"


def index_digest(directory, index_id, metadata, rows):
    """Hash immutable lexical inputs and actual logical Qdrant points across storage reopenings."""
    ready = json.loads((directory / "ready.json").read_bytes())
    bm25 = directory / "bm25.json"
    if (ready.get("index_id") != index_id or ready.get("chunks") != len(rows)
            or ready.get("dimensions") != 384 or any(ready.get(k) != v for k, v in metadata.items())
            or digest(bm25) != ready.get("lexical_sha256")):
        raise ValueError("Index metadata or lexical checksum mismatch")
    by_point = {str(uuid.uuid5(uuid.NAMESPACE_URL, row["chunk_id"])): row for row in rows}
    h = hashlib.sha256()
    h.update((directory / "ready.json").read_bytes())
    qdrant = directory / "qdrant"
    if not (qdrant / "meta.json").is_file():
        raise ValueError("Missing Qdrant storage")
    client = retrieval.QdrantClient(path=str(qdrant))
    try:
        offset = None
        while True:
            points, offset = client.scroll("chunks", limit=128, offset=offset, with_payload=True, with_vectors=True)
            for point in points:
                row = by_point.pop(str(point.id), None)
                if row is None or row != point.payload or len(point.vector) != 384:
                    raise ValueError("Unexpected Qdrant point or public payload mismatch")
                h.update(str(point.id).encode("ascii"))
                h.update(struct.pack("<384f", *point.vector))
            if offset is None:
                break
    finally:
        client.close()
    if by_point:
        raise ValueError("Incomplete Qdrant index")
    return h.hexdigest()


def initialize():
    verify(Path("/opt/hw4-public-assets"))
    for name, expected in CORPUS_SHA.items():
        if digest(DATA / name) != expected:
            raise ValueError("Committed corpus or tokenizer lock checksum mismatch: " + name)
    rows = retrieval.corpus()
    if any(row["publication_status"] != "approved" for row in rows):
        raise ValueError("Unexpected unpublished input")
    index_id, metadata = retrieval.fingerprint()
    indexes = DATA / "indexes"
    destination = indexes / index_id
    if destination.exists():
        receipt = json.loads((destination / SEAL).read_bytes())
        if receipt != {"version": 1, "digest": index_digest(destination, index_id, metadata, rows)}:
            raise ValueError("Public index integrity check failed; recreate only the disposable index volume")
        action = "verified"
    else:
        # The frozen builder already stages Qdrant atomically. Also seal its vector
        # contents before publishing to the serve path, including after a process crash.
        with tempfile.TemporaryDirectory(prefix=".hw4-build-", dir=indexes) as scratch:
            staging = Path(scratch)
            for name in ("chunks.jsonl", "manifest.jsonl", "models", "tokenizer"):
                (staging / name).symlink_to(DATA / name)
            original = retrieval.DATA
            try:
                retrieval.DATA = staging   # Dedicated setup process; inputs are read-only links.
                retrieval.build(fetch=False)
            finally:
                retrieval.DATA = original
            built = staging / "indexes" / index_id
            receipt = {"version": 1, "digest": index_digest(built, index_id, metadata, rows)}
            (built / SEAL).write_text(json.dumps(receipt) + "\n", encoding="ascii")
            built.rename(destination)
        action = "built"
    print(json.dumps({"component": "public_index", "status": action, "index_id": index_id,
                      "public_chunks": len(rows), "public_asset_hashes_verified": 5}), flush=True)


if __name__ == "__main__":
    initialize()

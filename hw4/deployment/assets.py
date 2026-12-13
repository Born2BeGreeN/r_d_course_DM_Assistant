"""Prepare or verify the five immutable public files used by frozen HW2 retrieval.

Run from the worktree root with Python 3.11+. No external models are called.
"""
import argparse
from contextlib import ExitStack
from dataclasses import dataclass
import hashlib
from pathlib import Path
from tempfile import NamedTemporaryFile
from urllib.request import urlopen
import shutil


ROOT = Path(__file__).resolve().parents[2]
DATA = ROOT / "data/hw2"
DEFAULT_BUNDLE = ROOT / ".hw4-public-assets"
ENCODER_REV = "614241f622f53c4eeff9890bdc4f31cfecc418b3"
ENCODER_SHA = "dd476dd0c2514e9b9be83aeb3853fac0763e0bdf4a71645407587d77c48a2d88"
RERANKER_REV = "1427fd652930e4ba29e8149678df786c240d8825"
ENCODER_URL = f"https://huggingface.co/intfloat/multilingual-e5-small/resolve/{ENCODER_REV}"
RERANKER_URL = f"https://huggingface.co/cross-encoder/mmarco-mMiniLMv2-L12-H384-v1/resolve/{RERANKER_REV}"
ONNX_FILE = "onnx/model_qint8_avx512_vnni.onnx"


@dataclass(frozen=True)
class Asset:
    path: str
    sha256: str
    url: str


ASSETS = (
    Asset(f"models/{ENCODER_SHA}/model.onnx", ENCODER_SHA, f"{ENCODER_URL}/{ONNX_FILE}"),
    Asset("tokenizer/tokenizer.json", "0b44a9d7b51c3c62626640cda0e2c2f70fdacdc25bbbd68038369d14ebdf4c39",
          f"{ENCODER_URL}/tokenizer.json"),
    Asset("tokenizer/sentence_bert_config.json", "948201d8329907aae938fa62f9ceeed53f5694dacc2b87b9f3b78b37ee986529",
          f"{ENCODER_URL}/sentence_bert_config.json"),
    Asset(f"models/{RERANKER_REV}/{ONNX_FILE}", "1825907d6c1a9001ff78124780bbde20a614a8c3df3b63409cf3c72c6fe5c8b4",
          f"{RERANKER_URL}/{ONNX_FILE}"),
    Asset(f"models/{RERANKER_REV}/tokenizer.json", "62c24cdc13d4c9952d63718d6c9fa4c287974249e16b7ade6d5a85e7bbb75626",
          f"{RERANKER_URL}/tokenizer.json"),
)
CORPUS_SHA = {
    "manifest.jsonl": "ffa3cec5d0a188bdac83fc3a4b2477ebb83ae94333054842a30e884c059e5c6b",
    "chunks.jsonl": "586532c9cf746de064106a3b0b9e4a5872eca3051a82de4b4a00e3f1eb8d78a8",
    "tokenizer/lock.json": "fa916aaae599c522d176616600cbb1ef4d7fe84f778116f3e38b9c92073d9d4e",
}


def digest(path):
    with path.open("rb") as source:
        return hashlib.file_digest(source, "sha256").hexdigest()


def check_layout(bundle):
    """Allow only this bundle, never someone's entire host model or document directory."""
    files = {Path(asset.path) for asset in ASSETS}
    folders = {parent for path in files for parent in path.parents}
    if bundle.is_symlink() or not bundle.is_dir():
        raise ValueError("Public bundle missing or symlinked. Run: python -m hw4.deployment.assets prepare")
    for entry in bundle.rglob("*"):
        if entry.is_symlink() or entry.relative_to(bundle) not in (folders if entry.is_dir() else files):
            raise ValueError("Unexpected entry in public model bundle; use a dedicated directory")


def verify(bundle):
    check_layout(bundle)
    for asset in ASSETS:
        path = bundle / asset.path
        if not path.is_file() or digest(path) != asset.sha256:
            raise ValueError(f"Missing or incorrect public asset SHA-256: {asset.path}. Run assets prepare.")


def prepare(bundle, source):
    bundle.mkdir(parents=True, exist_ok=True)
    check_layout(bundle)
    for asset in ASSETS:
        dest = bundle / asset.path
        if dest.is_file() and digest(dest) == asset.sha256:
            continue
        dest.parent.mkdir(parents=True, exist_ok=True)
        print(f"Preparing {asset.path}", flush=True)
        with ExitStack() as cleanup:
            stream = cleanup.enter_context((source / asset.path).open("rb") if source else urlopen(asset.url, timeout=180))
            with NamedTemporaryFile(dir=dest.parent, delete=False) as out:
                tmp = Path(out.name)
                cleanup.callback(tmp.unlink, missing_ok=True)
                shutil.copyfileobj(stream, out, length=1024 * 1024)
            if digest(tmp) != asset.sha256:
                raise ValueError("Public asset checksum mismatch: " + asset.path)
            tmp.chmod(0o644)
            tmp.replace(dest)
    verify(bundle)
    print(f"Verified {len(ASSETS)} public model/tokenizer files in {bundle}")


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("prepare", "verify"))
    parser.add_argument("--source", type=Path, help="existing HW2 data directory for an offline copy")
    parser.add_argument("--output", type=Path, default=DEFAULT_BUNDLE)
    args = parser.parse_args()
    if args.command == "prepare":
        prepare(args.output, args.source)
    else:
        verify(args.output)
        print("Verified public model/tokenizer files")

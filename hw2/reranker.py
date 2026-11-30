"""Pinned multilingual sequence-classification CrossEncoder on CPU."""

import argparse
from pathlib import Path
import tempfile
from urllib.request import urlopen

import numpy as np
import onnxruntime as ort
from tokenizers import Tokenizer

from hw2.retrieval import DATA, digest

MODEL = {
    "name": "cross-encoder/mmarco-mMiniLMv2-L12-H384-v1",
    "revision": "1427fd652930e4ba29e8149678df786c240d8825",
    "files": {
        "onnx/model_qint8_avx512_vnni.onnx": "1825907d6c1a9001ff78124780bbde20a614a8c3df3b63409cf3c72c6fe5c8b4",
        "tokenizer.json": "62c24cdc13d4c9952d63718d6c9fa4c287974249e16b7ade6d5a85e7bbb75626",
    },
    "max_pair_tokens": 512,
    "score": "raw_classifier_logit",
    "provider": "CPUExecutionProvider",
}


class Reranker:
    def __init__(self, fetch=False):
        directory = DATA / "models" / MODEL["revision"]
        for name, checksum in MODEL["files"].items():
            path = directory / name
            if not path.exists() and fetch:
                path.parent.mkdir(parents=True, exist_ok=True)
                url = f"https://huggingface.co/{MODEL['name']}/resolve/{MODEL['revision']}/{name}"
                with urlopen(url, timeout=180) as response, tempfile.NamedTemporaryFile(
                        dir=path.parent, delete=False) as output:
                    while block := response.read(1024 * 1024):
                        output.write(block)
                    temporary = Path(output.name)
                if digest(temporary) != checksum:
                    raise ValueError("Reranker download checksum mismatch")
                temporary.replace(path)
            if not path.exists():
                raise FileNotFoundError("CrossEncoder files missing. Run python -m hw2.reranker --fetch.")
            if digest(path) != checksum:
                raise ValueError("Reranker file checksum mismatch")
        self.tokenizer = Tokenizer.from_file(str(directory / "tokenizer.json"))
        self.tokenizer.no_truncation()
        self.tokenizer.no_padding()
        options = ort.SessionOptions()
        options.intra_op_num_threads = 4
        options.inter_op_num_threads = 1
        self.session = ort.InferenceSession(
            str(directory / "onnx/model_qint8_avx512_vnni.onnx"),
            sess_options=options, providers=["CPUExecutionProvider"])

    def score(self, query, passages):
        pairs = [self.tokenizer.encode(query, passage) for passage in passages]
        if any(len(pair.ids) > MODEL["max_pair_tokens"] for pair in pairs):
            raise ValueError("CrossEncoder pair exceeds 512 tokens; no automatic truncation")
        scores = []
        for start in range(0, len(pairs), 8):
            batch = pairs[start:start + 8]
            width = max(len(pair.ids) for pair in batch)
            ids = np.full((len(batch), width), self.tokenizer.token_to_id("<pad>"), dtype=np.int64)
            mask = np.zeros_like(ids)
            types = np.zeros_like(ids)
            for i, pair in enumerate(batch):
                ids[i, :len(pair.ids)] = pair.ids
                mask[i, :len(pair.ids)] = 1
                types[i, :len(pair.ids)] = pair.type_ids
            inputs = {"input_ids": ids, "attention_mask": mask, "token_type_ids": types}
            logits = self.session.run(None, {i.name: inputs[i.name] for i in self.session.get_inputs()})[0]
            if logits.shape != (len(batch), 1) or not np.isfinite(logits).all():
                raise ValueError("Unexpected CrossEncoder classifier output")
            scores.extend(float(value) for value in logits[:, 0])
        return scores, [len(pair.ids) for pair in pairs]


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--fetch", action="store_true")
    args = parser.parse_args()
    model = Reranker(args.fetch)
    print("Pinned CrossEncoder loaded on CPU.")

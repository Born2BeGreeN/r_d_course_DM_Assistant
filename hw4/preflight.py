"""HW2 read-only frozen protocol, corpus bytes, assets and profile checks."""
import json
from pathlib import Path
from hw2.retrieval import ROOT, DATA, digest, MODEL
from hw2.reranker import MODEL as RERANKER
from evals.hw2.e2e import preflight
from hw4.baseline import verify


def main():
    errors = preflight()[-1]
    for line in (DATA / 'manifest.jsonl').read_text(encoding='utf-8').splitlines():
        row = json.loads(line)
        path = ROOT / row['locator']
        if not path.is_file() or digest(path) != row['raw_sha256']:
            errors.append('Missing or mismatched corpus source: ' + row['locator'])
    assets = {'data/hw2/models/' + MODEL['sha256'] + '/model.onnx': MODEL['sha256']}
    assets.update({'data/hw2/models/' + RERANKER['revision'] + '/' + name: value
                   for name, value in RERANKER['files'].items()})
    lock = json.loads((DATA / 'tokenizer/lock.json').read_text())
    assets.update({'data/hw2/tokenizer/' + name: value for name, value in lock['sha256'].items()})
    errors.extend('Missing or mismatched model asset: ' + name for name in verify(ROOT, assets))
    print(json.dumps({'status': 'BLOCKED' if errors else 'PASS', 'errors': errors,
                      'asset_sha256': assets, 'model_inference': False}, indent=2))
    return 2 if errors else 0


if __name__ == '__main__':
    raise SystemExit(main())

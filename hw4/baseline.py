"""Read-only integrity checks. No model calls or historical artifact writes."""
import argparse
import hashlib
import json
from pathlib import Path
import subprocess

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / 'evals/hw4/inherited_sha256.json'


def sha(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


def verify(root, files):
    return [name for name, expected in files.items()
            if not (root / name).is_file() or sha(root / name) != expected]


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument('--capture', action='store_true')
    args = parser.parse_args()
    if args.capture:
        paths = subprocess.check_output(['git', 'ls-files', '-z'], cwd=ROOT).decode().split('\0')
        files = {p: sha(ROOT / p) for p in paths if p}
        with MANIFEST.open('x', encoding='utf-8') as stream:
            json.dump({'base_sha': subprocess.check_output(['git', 'rev-parse', 'HEAD'], cwd=ROOT).decode().strip(),
                       'files': files}, stream, indent=2)
    manifest = json.loads(MANIFEST.read_text(encoding='utf-8'))
    changed = verify(ROOT, manifest['files'])
    print(json.dumps({'status': 'FAIL' if changed else 'PASS', 'kind': 'offline_integrity',
                      'checked_files': len(manifest['files']), 'changed': changed}))
    return int(bool(changed))


if __name__ == '__main__':
    raise SystemExit(main())

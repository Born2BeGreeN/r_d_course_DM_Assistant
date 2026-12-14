"""Download the official pinned Linux release into disposable HW2 state, verify, extract CPU files.

Requires Python 3.14+ for standard-library zstd support (the gate still uses locked Python 3.12).
"""
from concurrent.futures import ThreadPoolExecutor
import hashlib
import json
from pathlib import Path
import shutil
import sys
import tarfile
import time
from urllib.request import Request, urlopen

from evals.hw4.step9.hw2_gate import ROOT
from evals.hw2.ollama_profile import PROFILE

URL = f"https://github.com/ollama/ollama/releases/download/v{PROFILE['ollama_version']}/ollama-linux-amd64.tar.zst"
SIZE = 1_678_084_821
SHA = 'cd138f8e33433ad7d5c227859e7dc04f6333e69fb1ad1729da5d972602064d7b'
BLOCK = 4 * 1024**2
N = (SIZE+BLOCK-1)//BLOCK


def main():
    target = ROOT/('hw4/runtime/hw2-official-linux-'+PROFILE['ollama_version'])
    parts = target/'parts'
    parts.mkdir(parents=True,exist_ok=True)
    def obtain(i):
        start = i*BLOCK
        end = min(SIZE, start+BLOCK)-1
        dest = parts/f'{i:04}'
        if dest.exists() and dest.stat().st_size == end-start+1:
            return
        req = Request(URL,headers={'Range':f'bytes={start}-{end}','User-Agent':'hw4-local-hw2-gate'})
        for attempt in range(4):
            try:
                with urlopen(req,timeout=90) as response:
                    if response.status != 206 or response.headers['Content-Range'] != f'bytes {start}-{end}/{SIZE}':
                        raise ValueError('unexpected release range')
                    data = response.read(end-start+2)
                if len(data) != end-start+1:
                    raise OSError('incomplete release range')
                tmp = dest.with_suffix('.part')
                tmp.write_bytes(data)
                tmp.replace(dest)
                return
            except OSError:
                if attempt == 3:
                    raise
                time.sleep(2**attempt)
    with ThreadPoolExecutor(max_workers=8) as pool:
        for n,_ in enumerate(pool.map(obtain,range(N)),1):
            if n%25 == 0 or n == N:
                print(f'{n}/{N} verified-size ranges',flush=True)
    archive = target/'official.tar.zst'
    digest = hashlib.sha256()
    with archive.open('wb') as stream:
        for i in range(N):
            data = (parts/f'{i:04}').read_bytes()
            digest.update(data)
            stream.write(data)
    if digest.hexdigest() != SHA:
        raise ValueError('official release sha256 differs')
    dst = target/'cpu'
    dst.mkdir(exist_ok=True)
    links = []
    # Preserve the public CPU binary/libraries from the checksummed archive, without mounting GPU runtimes.
    with tarfile.open(archive,'r|zst') as tar:
        for member in tar:
            path = Path(member.name)
            if path.is_absolute() or '..' in path.parts:
                raise ValueError('invalid release path')
            if not (member.isfile() or member.issym() or member.isdir()):
                continue
            if member.name == 'bin/ollama' or member.name.startswith('lib/ollama/'):
                if any(key in member.name.lower() for key in ('cuda','vulkan','rocm','mlx')):
                    continue
                # Linux symlinks in Windows sandboxes require privileges. Materialize their bytes at the end.
                if member.issym():
                    copied = dst/path
                    source = (copied.parent/member.linkname).resolve()
                    if not source.is_relative_to(dst.resolve()):
                        raise ValueError('release link outside target')
                    links.append((copied,source))
                    continue
                tar.extract(member, path=dst, filter='data')
    while links:
        pending = []
        for copied,source in links:
            if source.is_file():
                shutil.copyfile(source,copied)
            else:
                pending.append((copied,source))
        if len(pending) == len(links):
            raise ValueError('unresolved CPU library link')
        links = pending
    if not (dst/'bin/ollama').is_file():
        raise ValueError('CPU executable missing')
    with (dst/'bin/ollama').open('rb') as binary:
        exe_sha = hashlib.file_digest(binary,'sha256').hexdigest()
    (target/'verified.json').write_text(json.dumps(dict(url=URL,bytes=SIZE,sha256=SHA,
        executable_sha256=exe_sha),indent=2))
    return 0


if __name__ == '__main__':
    sys.exit(main())

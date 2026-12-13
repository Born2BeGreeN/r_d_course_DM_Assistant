"""Cache exact Linux wheels on the host if a container download is slow or interrupted."""
from concurrent.futures import ThreadPoolExecutor
import hashlib
from itertools import product
import json
from pathlib import Path
import re
import subprocess
import sys
import time
import tomllib
from urllib.request import Request, urlopen

from evals.hw4.step9.hw2_gate import ROOT

UV_WHEEL = dict(url='https://files.pythonhosted.org/packages/3a/ad/3c2a81d66d1839063662e5b6c0002ec31f8ee987dbc5295747627ca6160a/'
                    'uv-0.13.5-py3-none-manylinux_2_17_x86_64.manylinux2014_x86_64.whl',
                hash='sha256:fa8d26e08e34c29c0c4e820cf3181757086d547240b4f4d31ff1d8bd810ca946',size=17211825)
BLOCK = 2*1024**2


def main(name):
    if not re.fullmatch('[a-z0-9]{1,36}',name):
        raise ValueError('invalid invocation ID')
    runner = 'hw4-step9-hw2-'+name+'-runner'
    repo = ROOT/'hw4/runtime'/('hw2-step9-'+name)/'repo'
    dest = repo/'.wheelhouse'
    dest.mkdir(exist_ok=True)
    target = json.loads(subprocess.check_output(['docker','exec',runner,'python','-c',
        'from pip._vendor.packaging.tags import sys_tags; import json; print(json.dumps(list(map(str,sys_tags()))))']))
    priority = {tag:i for i,tag in enumerate(target)}
    wheels = {'uv': UV_WHEEL}
    for pkg in tomllib.loads((repo/'hw2/uv.lock').read_text())['package']:
        compatible = []
        for wheel in pkg.get('wheels',[]):
            name_parts = wheel['url'].rsplit('/',1)[1].removesuffix('.whl').split('-')[-3:]
            tags = ('-'.join(p) for p in product(*(s.split('.') for s in name_parts)))
            ranking = min((priority[t] for t in tags if t in priority),default=None)
            if ranking is not None:
                compatible.append((ranking,wheel['url'],wheel))
        if compatible:
            wheels[pkg['name']] = min(compatible)[2]
    chunks = []
    for pkg,wheel in wheels.items():
        path = dest/wheel['url'].rsplit('/',1)[1]
        if path.exists():
            with path.open('rb') as f:
                if 'sha256:'+hashlib.file_digest(f,'sha256').hexdigest()==wheel['hash']:
                    continue
        chunks.extend((pkg,wheel,start) for start in range(0,wheel['size'],BLOCK))
    def fetch(task):
        pkg,wheel,start = task
        end = min(wheel['size'],start+BLOCK)-1
        part = dest/f'{pkg}.{start}.chunk'
        if part.exists() and part.stat().st_size == end-start+1:
            return
        req = Request(wheel['url'],headers={'Range':f'bytes={start}-{end}','User-Agent':'hw4-local-hw2-gate'})
        for retry in range(5):
            try:
                with urlopen(req,timeout=90) as r:
                    if r.status != 206 or r.headers['Content-Range'] != f'bytes {start}-{end}/{wheel["size"]}':
                        raise ValueError('unexpected wheel range')
                    data=r.read(end-start+2)
                if len(data)!=end-start+1:
                    raise OSError('partial wheel range')
                part.write_bytes(data)
                return
            except OSError:
                if retry==4:
                    raise
                time.sleep(2**retry)
    print('compatible wheels',len(wheels),'bytes',sum(w['size'] for w in wheels.values()),flush=True)
    with ThreadPoolExecutor(max_workers=8) as pool:
        for _ in pool.map(fetch,chunks):
            pass
    records = []
    for pkg,wheel in wheels.items():
        filename = wheel['url'].rsplit('/',1)[1]
        path = dest/filename
        if not path.exists():
            with path.open('xb') as f:
                for start in range(0,wheel['size'],BLOCK):
                    f.write((dest/f'{pkg}.{start}.chunk').read_bytes())
        with path.open('rb') as f:
            if 'sha256:'+hashlib.file_digest(f,'sha256').hexdigest() != wheel['hash']:
                raise ValueError('wheel sha256 differs: '+pkg)
        if pkg!='uv':
            records.append(f"{pkg}=={filename.split('-')[1]} --hash={wheel['hash']}")
    (dest/'requirements.txt').write_text('\n'.join(records)+'\n',encoding='utf8')
    print('verified',len(wheels),'wheels against frozen lock and pinned uv digest',flush=True)


if __name__=='__main__':
    main(sys.argv[1])

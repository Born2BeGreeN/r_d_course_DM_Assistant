"""Copy only newly emitted reports/traces, preserving relative paths for audit."""
from pathlib import Path
import os
import shutil

root = Path(__file__).resolve().parents[1]
ci = root/'results/hw2/ci'
out = (root/os.environ.get('HW2_CI_OUTPUT', ci)).resolve()
out.mkdir(parents=True, exist_ok=True)
marker = out/'start.marker'
if marker.exists():
    start = marker.stat().st_mtime_ns
    for name in ('answers', 'e2e_v5'):
        for path in (root/'results/hw2'/name).rglob('*'):
            if not path.is_relative_to(out) and path.is_file() and path.stat().st_mtime_ns >= start:
                target = out/'artifacts'/path.relative_to(root)
                target.parent.mkdir(parents=True, exist_ok=True)
                shutil.copy2(path, target)

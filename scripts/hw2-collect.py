"""Copy only newly emitted reports/traces, preserving relative paths for audit."""
from pathlib import Path
import shutil

root = Path(__file__).resolve().parents[1]
out = root/'results/hw2/ci'
out.mkdir(parents=True, exist_ok=True)
marker = out/'start.marker'
if marker.exists():
    start = marker.stat().st_mtime
    for path in (root/'results/hw2').rglob('*'):
        if path.is_file() and not path.is_relative_to(out) and path.stat().st_mtime >= start:
            target = out/'artifacts'/path.relative_to(root)
            target.parent.mkdir(parents=True, exist_ok=True)
            shutil.copy2(path, target)

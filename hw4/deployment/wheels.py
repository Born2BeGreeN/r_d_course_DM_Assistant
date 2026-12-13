"""Prepare a dedicated, checksummed public wheelhouse for the exact Linux image."""
import argparse
from concurrent.futures import ThreadPoolExecutor
from contextlib import suppress
import hashlib
from itertools import product
import json
from pathlib import Path
import shutil
import subprocess
from tempfile import NamedTemporaryFile
import time
import tomllib
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parents[2]
IMAGE = "python:3.12.12-slim@sha256:f3fa41d74a768c2fce8016b98c191ae8c1bacd8f1152870a3f9f87d350920b7c"
UV = {
    "url": "https://files.pythonhosted.org/packages/3a/ad/3c2a81d66d1839063662e5b6c0002ec31f8ee987dbc5295747627ca6160a/"
           "uv-0.13.5-py3-none-manylinux_2_17_x86_64.manylinux2014_x86_64.whl",
    "hash": "sha256:fa8d26e08e34c29c0c4e820cf3181757086d547240b4f4d31ff1d8bd810ca946",
    "size": 17211825,
}
BLOCK = 1024 * 1024


def matches(path, wheel):
    if not path.is_file() or path.stat().st_size != wheel["size"]:
        return False
    with path.open("rb") as stream:
        return "sha256:" + hashlib.file_digest(stream, "sha256").hexdigest() == wheel["hash"]


def selection():
    # Even on a Windows client select compatible wheels with the target image's
    # own tags. The image is the same immutable one used for all three venvs.
    command = ["docker", "run", "--rm", "--network", "none", "--platform", "linux/amd64", IMAGE, "python", "-c",
               "import json; from pip._vendor.packaging.tags import sys_tags; print(json.dumps(list(map(str,sys_tags()))))"]
    tags = json.loads(subprocess.check_output(command))
    priority = {s: i for i, s in enumerate(tags)}
    wheels = {UV["url"].rsplit("/", 1)[1]: UV}
    for project in ("hw2", "hw3", "hw4"):
        lock = tomllib.loads((ROOT / project / "uv.lock").read_text(encoding="utf8"))
        for pkg in lock["package"]:
            ranked = []
            for wheel in pkg.get("wheels", []):
                name = wheel["url"].rsplit("/", 1)[1]
                segments = name.removesuffix(".whl").split("-")[-3:]
                ranks = [priority[tag] for parts in product(*(s.split(".") for s in segments))
                         if (tag := "-".join(parts)) in priority]
                if ranks:
                    ranked.append((min(ranks), name, wheel))
            if ranked:
                _, name, wheel = min(ranked)
                if name in wheels and wheel["hash"] != wheels[name]["hash"]:
                    raise ValueError("Conflicting wheel hashes in frozen locks: " + name)
                wheels[name] = wheel
    return wheels


def part_path(parts, wheel, start):
    return parts / (wheel["hash"].removeprefix("sha256:") + f"-{start}.part")


def download(task):
    parts, wheel, start = task
    end = min(wheel["size"], start + BLOCK) - 1
    length = end - start + 1
    target = part_path(parts, wheel, start)
    if target.is_file() and target.stat().st_size == length:
        return
    request = Request(wheel["url"], headers={"Range": f"bytes={start}-{end}", "User-Agent": "HW4-public-wheelhouse"})
    for attempt in range(5):
        try:
            with urlopen(request, timeout=60) as response:
                if response.status == 206:
                    if response.headers.get("Content-Range") != f"bytes {start}-{end}/{wheel['size']}":
                        raise ValueError("Incorrect wheel byte range")
                elif not (response.status == 200 and start == 0 and length == wheel["size"]):
                    raise ValueError("Registry did not honor a partial wheel request")
                block = response.read(length + 1)
            if len(block) != length:
                raise OSError("Interrupted wheel transfer")
            with NamedTemporaryFile(dir=parts, delete=False) as stream:
                stream.write(block)
                path = Path(stream.name)
            path.replace(target)
            return
        except OSError:
            if attempt == 4:
                raise
            time.sleep(2 ** attempt)


def prepare(wheels, folder, source):
    folder.mkdir(parents=True, exist_ok=True)
    allowed = set(wheels) | {"wheelhouse.json", ".dockerignore"}
    if folder.is_symlink() or any(p.name not in allowed or p.is_symlink() or not p.is_file() for p in folder.iterdir()):
        raise ValueError("Choose a dedicated public wheelhouse with no unrelated files")
    parts = folder.with_name(folder.name + ".parts")
    parts.mkdir(parents=True, exist_ok=True)
    missing = {}
    for name, wheel in wheels.items():
        dest = folder / name
        if matches(dest, wheel):
            continue
        if source is not None and matches(source / name, wheel):
            with NamedTemporaryFile(dir=parts, delete=False) as stream, (source / name).open("rb") as src:
                shutil.copyfileobj(src, stream)
                copied = Path(stream.name)
            if not matches(copied, wheel):
                copied.unlink()
                raise ValueError("Changed source wheel: " + name)
            copied.replace(dest)
        else:
            missing[name] = wheel
    tasks = [(parts, w, i) for w in missing.values() for i in range(0, w["size"], BLOCK)]
    print(f"Selected {len(wheels)} public wheels. Fetching {len(missing)}, {sum(w['size'] for w in missing.values())} bytes.", flush=True)
    with ThreadPoolExecutor(max_workers=8) as pool:
        for _ in pool.map(download, tasks):
            pass
    for name, wheel in missing.items():
        files = [part_path(parts, wheel, i) for i in range(0, wheel["size"], BLOCK)]
        with NamedTemporaryFile(dir=parts, delete=False) as built:
            output = Path(built.name)
            for part in files:
                with part.open("rb") as src:
                    shutil.copyfileobj(src, built)
        try:
            if not matches(output, wheel):
                raise ValueError("Wheel hash mismatch; rerun to download again: " + name)
            output.replace(folder / name)
        finally:
            output.unlink(missing_ok=True)
            for part in files:
                part.unlink(missing_ok=True)
    for name, wheel in wheels.items():
        if not matches(folder / name, wheel):
            raise ValueError("Incomplete public wheelhouse: " + name)
    marker = {name: wheel["hash"] for name, wheel in sorted(wheels.items())}
    (folder / "wheelhouse.json").write_text(json.dumps(marker, indent=2) + "\n", encoding="ascii")
    # This is a distinct BuildKit context. Keep later local additions out even
    # if an operator drops an unrelated file here after verification.
    rules = ["**", "!wheelhouse.json", *["!" + name for name in sorted(wheels)]]
    (folder / ".dockerignore").write_text("\n".join(rules) + "\n", encoding="ascii")
    print(f"Verified {len(wheels)} wheels in {folder}", flush=True)
    with suppress(OSError):
        parts.rmdir()


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("command", choices=("prepare",))
    parser.add_argument("--source", type=Path, help="reuse only matching official wheels in this folder")
    parser.add_argument("--output", type=Path, default=ROOT / ".hw4-public-wheels")
    args = parser.parse_args()
    prepare(selection(), args.output, args.source)

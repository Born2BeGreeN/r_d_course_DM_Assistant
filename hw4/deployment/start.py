"""Single-process Linux image entry point. Exit before serving on corrupt or missing inputs."""
import asyncio
import fcntl
import os
import subprocess
import sys

from hw3.contracts import ROOT
from hw4.deployment.probe import probe


def main():
    # Keep exclusive ownership through exec. A second API must never share
    # embedded Qdrant or race initialization against a running process.
    with (ROOT / "data/hw2/indexes/.hw4-owner.lock").open("ab") as lock:
        try:
            fcntl.flock(lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except BlockingIOError:
            raise SystemExit("HW4 public index volume already in use by another API")
        os.set_inheritable(lock.fileno(), True)
        child_env = {k: v for k, v in os.environ.items()
                     if k in {"HOME", "PATH", "LANG", "LC_ALL", "PYTHONNOUSERSITE", "PYTHONUTF8",
                              "PYTHONDONTWRITEBYTECODE", "PYTHONUNBUFFERED"}}
        subprocess.run([str(ROOT / "hw2/.venv/bin/python"), "-s", "-m", "hw4.deployment.index"],
                       cwd=ROOT, env=child_env, check=True)
        asyncio.run(probe())
        os.execv(sys.executable, [sys.executable, "-m", "uvicorn", "hw4.api:create_app", "--factory",
                                  "--workers", "1", "--no-access-log", "--host", "0.0.0.0", "--port", "8000"])


if __name__ == "__main__":
    main()

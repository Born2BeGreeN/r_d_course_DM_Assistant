"""Check production Compose Redis with a one-shot container on its private network."""
import argparse
from pathlib import Path
import subprocess
import sys
from uuid import uuid4


ROOT = Path(__file__).resolve().parents[2]
VERIFY = """
import asyncio
from hw4.redis_smoke import verify as verify_limits
from hw4.job_redis_smoke import verify as verify_jobs

async def check():
    assert __debug__
    url = 'redis://redis:6379/0'
    await verify_limits(url)
    print('PASS real Redis: concurrent reservations, replay, rate deadline and expiry, cache expiry.', flush=True)
    await verify_jobs(url)
    print('PASS real Redis: bounded enqueue/claim, owner isolation, restart recovery and expiry.', flush=True)

asyncio.run(check())
"""


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--image', help='already built local HW4 image, otherwise build the root Dockerfile')
    image = parser.parse_args().image
    project = 'hw4-ci-redis-' + uuid4().hex[:12]
    compose = ['docker', 'compose', '-f', str(ROOT/'compose.yaml'), '-p', project]
    subprocess.run([*compose, 'config', '--quiet'], check=True)
    try:
        if image is None:
            subprocess.run([*compose, 'build', 'api'], check=True)
        subprocess.run([*compose, 'up', '-d', '--wait', '--wait-timeout', '90', 'redis'], check=True)
        subprocess.run(['docker', 'run', '--rm', '--read-only', '--cap-drop', 'ALL',
                        '--security-opt', 'no-new-privileges', '--network', project+'_storage',
                        '--entrypoint', '/app/hw4/.venv/bin/python', image or project+'-api',
                        '-B', '-c', VERIFY], check=True)
    finally:
        cleanup = [*compose, 'down', '--volumes']
        if image is None:
            cleanup += ['--rmi', 'local']
        subprocess.run(cleanup, check=True)


if __name__ == '__main__':
    try:
        main()
    except (OSError, subprocess.CalledProcessError):
        print('Compose Redis integration did not complete successfully.', file=sys.stderr)
        sys.exit(1)

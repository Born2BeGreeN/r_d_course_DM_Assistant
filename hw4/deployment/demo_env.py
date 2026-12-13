"""Provision distinct local demo credentials in the ignored root .env, without printing them."""
import json
import os
from pathlib import Path
import re
import secrets


def provision(path):
    if path.is_symlink():
        raise ValueError('Use a regular root .env file')
    grants = (
        {'principal': 'public-demo', 'campaigns': []},
        {'principal': 'demo-dm', 'campaigns': ['A']},
        {'principal': 'demo-dm', 'campaigns': ['A'], 'can_confirm': True},
        {'principal': 'demo-operator', 'campaigns': [], 'can_observe': True},
    )
    descriptor = os.open(path, os.O_RDWR | os.O_APPEND | os.O_CREAT, 0o600)
    with os.fdopen(descriptor, 'r+b') as stream:
        content = stream.read().removeprefix(b'\xef\xbb\xbf')
        if b'\x00' in content:
            raise ValueError('Save the existing .env as UTF-8 first')
        if re.search(rb'(?m)^\s*(?:export\s+)?HW4_API_KEYS_JSON\s*=', content):
            print('Existing HW4_API_KEYS_JSON retained. No key was displayed.')
            return
        if os.name == 'posix':
            os.fchmod(stream.fileno(), 0o600)
        mappings = {secrets.token_hex(32): grant for grant in grants}
        stream.write(("\nHW4_API_KEYS_JSON='" + json.dumps(mappings, separators=(',', ':')) + "'\n").encode())
    print('Created the public, campaign A, human-confirm and operator grants in .env.')


if __name__ == '__main__':
    if not Path('compose.yaml').is_file():
        raise SystemExit('Run this command from the HW4 repository root')
    provision(Path('.env'))

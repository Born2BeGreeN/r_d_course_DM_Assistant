import json
from hw3.contracts import ROOT, check, ContractError, encode

VERSION = '3.0.0'
NAMES = ('get_session_note', 'save_session_note')


def schema(name, direction):
    if name not in NAMES or direction not in ('input', 'output'):
        raise ContractError('Unknown contract')
    return json.loads((ROOT / f'prompts/hw3/tools/v3/{name}.{direction}.schema.json').read_text(encoding='utf-8'))


def validate(name, direction, value):
    limit = 16384 if direction == 'input' else 32768
    if len(encode(value)) > limit:
        raise ContractError('INPUT_TOO_LARGE' if direction == 'input' else 'INVALID_OUTPUT')
    check(value, schema(name, direction))
    return value


def failure(code):
    return {'contract_version': VERSION, 'status': 'error', 'error': {'code': code, 'message': code}}

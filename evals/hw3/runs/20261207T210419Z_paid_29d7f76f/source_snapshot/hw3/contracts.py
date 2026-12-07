import json
from pathlib import Path
import re

ROOT = Path(__file__).resolve().parents[1]
TOOLS = frozenset(('search_adventure', 'get_session_note', 'save_session_note'))
MAX_INPUT_BYTES = 16384
MAX_OUTPUT_BYTES = 131072


class ContractError(ValueError):
    pass


def check(value, schema):
    if 'oneOf' in schema:
        matches = 0
        for branch in schema['oneOf']:
            try:
                check(value, branch)
                matches += 1
            except ContractError:
                pass
        if matches != 1:
            raise ContractError('Value must match exactly one schema branch')
        return
    if 'const' in schema and (type(value) is not type(schema['const']) or value != schema['const']):
        raise ContractError('Invalid constant')
    if 'enum' in schema and value not in schema['enum']:
        raise ContractError('Invalid enum value')
    kind = schema.get('type')
    types = {'object': dict, 'array': list, 'string': str, 'integer': int, 'boolean': bool, 'null': type(None)}
    if kind and type(value) is not types[kind]:
        raise ContractError('Invalid value type')
    if kind == 'object':
        if set(value) - set(schema['properties']) or set(schema['required']) - set(value):
            raise ContractError('Unknown or missing fields')
        for key, item in value.items():
            check(item, schema['properties'][key])
    elif kind == 'array':
        if len(value) > schema['maxItems']:
            raise ContractError('Too many items')
        for item in value:
            check(item, schema['items'])
    elif kind == 'string':
        if not schema.get('minLength', 0) <= len(value) <= schema.get('maxLength', MAX_OUTPUT_BYTES):
            raise ContractError('String length out of bounds')
        if 'pattern' in schema and not re.search(schema['pattern'], value):
            raise ContractError('Invalid string format')
    elif kind == 'integer':
        if not schema['minimum'] <= value <= schema['maximum']:
            raise ContractError('Integer out of bounds')


def validate(tool, direction, value):
    if tool not in TOOLS or direction not in ('input', 'output'):
        raise ContractError('Unknown contract')
    schema = json.loads((ROOT / f'prompts/hw3/tools/v1/{tool}.{direction}.schema.json').read_text(encoding='utf-8'))
    check(value, schema)
    limit = MAX_INPUT_BYTES if direction == 'input' else MAX_OUTPUT_BYTES
    if len(encode(value)) > limit:
        raise ContractError('Payload byte limit exceeded')
    return value


def encode(value):
    return json.dumps(value, ensure_ascii=False, allow_nan=False, separators=(',', ':')).encode('utf-8')


def decode(raw):
    def pairs(items):
        result = {}
        for key, value in items:
            if key in result:
                raise ContractError('Duplicate JSON key')
            result[key] = value
        return result
    def reject(_):
        raise ContractError('Non-finite JSON number')
    return json.loads(raw, object_pairs_hook=pairs, parse_constant=reject)


def failure(code, message):
    return {'contract_version': '1.0.0', 'status': 'error', 'error': {'code': code, 'message': message}}

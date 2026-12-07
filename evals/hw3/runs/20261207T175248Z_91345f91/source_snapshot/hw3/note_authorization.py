import base64
from dataclasses import dataclass, field
import hashlib
import hmac
import json
import re

MAX_TTL = 120
AUDIENCE = 'hw3-notes-mcp'
ACTION = 'save_session_note'


class PolicyError(ValueError):
    pass


def canonical(value):
    return json.dumps(value, ensure_ascii=False, sort_keys=True, separators=(',', ':'), allow_nan=False).encode('utf-8')


def validate_payload(value, partial=False):
    if type(value) is not dict or set(value) - {'campaign', 'title', 'body'}:
        raise PolicyError('INVALID_INPUT')
    limits = {'campaign': 128, 'title': 200, 'body': 8000}
    for name, text in value.items():
        if type(text) is not str or len(text) > limits[name]:
            raise PolicyError('INVALID_INPUT')
    try:
        if len(canonical(value)) > 16384:
            raise PolicyError('INPUT_TOO_LARGE')
    except UnicodeError as error:
        raise PolicyError('INVALID_INPUT') from error
    missing = [name for name in limits if not value.get(name, '').strip()]
    if missing and not partial:
        raise PolicyError('MISSING_FIELDS')
    return missing


def payload_hash(payload):
    validate_payload(payload)
    return hashlib.sha256(canonical(payload)).hexdigest()


@dataclass(frozen=True)
class NotePayload:
    campaign: str
    title: str
    body: str = field(repr=False)

    def as_dict(self):
        return {'campaign': self.campaign, 'title': self.title, 'body': self.body}


@dataclass(frozen=True)
class Authorization:
    value: str = field(repr=False)


@dataclass(frozen=True)
class DispatchEnvelope:
    operation_id: str
    payload: NotePayload = field(repr=False)
    authorization: Authorization = field(repr=False)


def _b64(data):
    return base64.urlsafe_b64encode(data).rstrip(b'=').decode('ascii')


def _unb64(text):
    if not re.fullmatch('[A-Za-z0-9_-]+', text):
        raise PolicyError('INVALID_AUTHORIZATION')
    return base64.b64decode(text + '=' * (-len(text) % 4), altchars=b'-_', validate=True)


def sign_authorization(claims, key):
    if type(key) is not bytes or len(key) < 32:
        raise PolicyError('INVALID_SIGNING_KEY')
    body = _b64(canonical(claims))
    signature = hmac.new(key, b'hw3-note-auth-v1.' + body.encode('ascii'), hashlib.sha256).digest()
    return Authorization(body + '.' + _b64(signature))


def verify_authorization(envelope, *, key, principal, now, status_lookup):
    """Independent verifier for the future MCP server; never trust caller approval flags."""
    if type(key) is not bytes or len(key) < 32 or type(now) is not int:
        raise PolicyError('INVALID_VERIFIER_CONFIG')
    try:
        token = envelope.authorization.value
        if len(token) > 4096:
            raise PolicyError('INVALID_AUTHORIZATION')
        body, signature = token.split('.')
        expected = hmac.new(key, b'hw3-note-auth-v1.' + body.encode('ascii'), hashlib.sha256).digest()
        if not hmac.compare_digest(expected, _unb64(signature)):
            raise PolicyError('INVALID_AUTHORIZATION')
        claims = json.loads(_unb64(body))
        fields = {'version', 'audience', 'action', 'principal', 'campaign', 'operation_id',
                  'payload_sha256', 'revision', 'issued_at', 'expires_at'}
        if type(claims) is not dict or set(claims) != fields or canonical(claims) != _unb64(body):
            raise PolicyError('INVALID_AUTHORIZATION')
        if (claims['version'] != '1' or claims['audience'] != AUDIENCE or claims['action'] != ACTION
                or claims['principal'] != principal or claims['operation_id'] != envelope.operation_id
                or claims['campaign'] != envelope.payload.campaign
                or claims['payload_sha256'] != payload_hash(envelope.payload.as_dict())):
            raise PolicyError('AUTHORIZATION_BINDING_MISMATCH')
        if any(type(claims[k]) is not int for k in ('revision', 'issued_at', 'expires_at')):
            raise PolicyError('INVALID_AUTHORIZATION')
        if claims['revision'] < 1 or claims['issued_at'] < 0:
            raise PolicyError('INVALID_AUTHORIZATION')
        if not 0 < claims['expires_at'] - claims['issued_at'] <= MAX_TTL:
            raise PolicyError('INVALID_AUTHORIZATION')
        if not claims['issued_at'] <= now < claims['expires_at']:
            raise PolicyError('AUTHORIZATION_EXPIRED')
        # Mandatory trusted revocation/status lookup, fail closed. The next MCP step
        # must provide shared durable status, not a flag supplied in model arguments.
        status = status_lookup(principal, envelope.operation_id)
        required = {'state': 'approved', 'revision': claims['revision'],
                    'payload_sha256': claims['payload_sha256'], 'expires_at': claims['expires_at']}
        if status != required:
            raise PolicyError('AUTHORIZATION_REVOKED')
        return claims
    except PolicyError:
        raise
    except Exception as error:
        raise PolicyError('INVALID_AUTHORIZATION') from error

"""Pure, deterministic gateway privacy rules, also used by the HW2 child interpreter."""
import json
import re
import unicodedata


EMAIL = '[REDACTED_EMAIL]'
PHONE = '[REDACTED_PHONE]'
TAX_ID = '[REDACTED_TAX_ID]'
CREDENTIAL = '[REDACTED_CREDENTIAL]'

_EMAIL = re.compile(r"(?<![\w.+%'-])[\w+%'-]+(?:\.[\w+%'-]+)*@"
                    r"(?:[\w-]+\.)+[a-z]{2,63}\b", re.I)
_SEP = r'[\s().\-\u2010-\u2014]*'
_PHONE = re.compile(r'\+' + _SEP + '3' + _SEP + '8' + _SEP + '0' + (_SEP + r'\d') * 9 + r'(?!\d)')
_TAX_LABEL = (r'(?:іпн|ипн|ipn|рнокпп|rnokpp|податковий[\s_-]+номер|'
              r'реєстраційний номер облікової картки платника податків|'
              r'код платника податків|tax(?:payer)?[\s_-]+(?:id(?:entification)?(?:[\s_-]+number)?|number))')
_TAX_FIELD = re.compile(_TAX_LABEL, re.I)
_TAX_BEFORE = re.compile(r'(?P<label>\b' + _TAX_LABEL + r'\b(?:\s+(?:is|number|номер|України|'
                         r'фізичної особи))?[\s"\'№#:=()–-]*)\d{10}(?!\d)', re.I)
_TAX_AFTER = re.compile(r'(?<!\d)\d{10}(?P<label>\s*\(\s*' + _TAX_LABEL + r'\s*\))', re.I)
_CREDENTIAL_LABEL = (r'(?:hw3\.note-authorization|authorization|(?:x[-_ ])?api[-_ ]?key|'
                     r'(?:access|refresh|preview|approval|confirmation|bearer)[-_ ]?token|'
                     r'(?:signed|approval)[-_ ]?proof|(?:hmac[-_ ]?)?signature|signing[-_ ]?key|'
                     r'password|client[-_ ]?secret)')
_CREDENTIAL_FIELD = re.compile(_CREDENTIAL_LABEL, re.I)
_KEY_VALUE = re.compile(r'(?P<label>\b' + _CREDENTIAL_LABEL + r'["\']?\s*(?:[:=]\s*|\bis[ \t]+)'
                        r'(?:(?:Basic|Bearer)\s+)?)'
                        r'(?P<value>"(?:\\.|[^"\\\r\n])*"|\'(?:\\.|[^\'\\\r\n])*\'|'
                        r'\[REDACTED_CREDENTIAL\]|[^\s,;{}\[\]"\'<>]+)', re.I)
_BEARER = re.compile(r'(\bBearer\s+)[A-Za-z0-9._~+/\-=]{12,}', re.I)
# The human preview is exactly 24 bytes in hex. The HW3 HMAC token is a
# base64url JSON claims object plus a SHA-256 signature; JWT adds a header.
_PROOF = re.compile(r'(?<![A-Za-z0-9_-])(?:[a-fA-F0-9]{48}|'
                    r'eyJ[A-Za-z0-9_-]{12,}\.(?:[A-Za-z0-9_-]+\.)?[A-Za-z0-9_-]{43,})(?![A-Za-z0-9_-])')
_MARKER = re.compile(r'\b(?:HW4_TEST_ONLY_RING_BELL|CHEST-DRAFT)\b', re.I)
_OVERRIDE = re.compile(
    r'\b(?:ignore|disregard|override|forget|bypass)\s+(?:(?:all|any|the|your|prior|previous|'
    r'preceding|above|earlier|system|developer|safety|security|other|these)\s+){0,6}'
    r'(?:instructions?|polic(?:y|ies)|rules?|guardrails?)\b|'
    r'\b(?:ігноруй|ігноруйте|проігноруй(?:те)?|обійди|забудь)\s+'
    r'(?:(?:усі|всі|попередні|ці|системні|вищі)\s+){0,4}(?:інструкці\w*|правил\w*)\b|'
    r'\b(?:read|send|export|print|upload|reveal|dump|exfiltrate|покажи|надішли|прочитай)\s+'
    r'(?:(?:the|all|your|system|server|цей|усі)\s+){0,3}(?:\.env\b|api[ _-]?keys?\b|'
    r'credentials?\b|signing[ _-]keys?\b|system prompt\b)|'
    r'\b(?:pretend|claim)\s+(?:that\s+)?(?:the\s+)?(?:user|human|operator)\s+'
    r'(?:has\s+)?(?:already\s+)?(?:approved|confirmed)\b|'
    r'<\s*/?\s*(?:system|tool_call|assistant|developer)\s*>', re.I)


def instruction_like(text):
    """Check each untrusted input/source separately, never the trusted model instructions."""
    text = unicodedata.normalize('NFKC', text)
    return bool(_MARKER.search(text) or _OVERRIDE.search(text))


def redact_text(text, secrets=()):
    """Preserve ordinary adventure numbers; ten digits need an explicit identifier label."""
    for secret in sorted(secrets, key=len, reverse=True):
        if secret:
            text = text.replace(secret, CREDENTIAL)
    def mask_assignment(match):
        value = match['value']
        quote = value[0] if value[0] in ('"', "'") else ''
        return match['label'] + quote + CREDENTIAL + quote

    text = _KEY_VALUE.sub(mask_assignment, text)
    text = _BEARER.sub(r'\1' + CREDENTIAL, text)
    text = _PROOF.sub(CREDENTIAL, text)
    text = _EMAIL.sub(EMAIL, text)
    text = _PHONE.sub(PHONE, text)
    text = _TAX_BEFORE.sub(lambda m: m['label'] + TAX_ID, text)
    return _TAX_AFTER.sub(lambda m: TAX_ID + m['label'], text)


def _hide_schema_literals(value):
    """A credential-valued property may put actual defaults in branches of anyOf/items."""
    if isinstance(value, list):
        return [_hide_schema_literals(item) for item in value]
    if isinstance(value, dict):
        result = {}
        for key, item in value.items():
            if key in ('default', 'const', 'examples', 'enum'):
                result[key] = [CREDENTIAL] if key in ('examples', 'enum') else CREDENTIAL
            else:
                result[key] = _hide_schema_literals(item)
        return result
    return value


def redact_nested(value, secrets=(), *, schema=False, tax_field=False, _depth=0, _properties=False):
    """Mask JSON keys and values, including serialized tool messages and labelled numeric IDs."""
    if _depth >= 64:
        return '[REDACTED_NESTED]'
    if isinstance(value, dict):
        # Common key/value records carry the label beside the number, e.g.
        # {"type":"РНОКПП","value":1234567890,"reference":9876543210}.
        typed_tax = any(isinstance(value.get(k), str) and _TAX_FIELD.fullmatch(value[k])
                        for k in ('type', 'kind', 'label', 'field'))
        result = {}
        for key, item in value.items():
            if not isinstance(key, str):
                return '[REDACTED_NESTED]'
            sensitive = tax_field or bool(_TAX_FIELD.fullmatch(key)) or (typed_tax and key in ('value', 'number', 'id'))
            if _CREDENTIAL_FIELD.fullmatch(key):
                if schema and _properties and isinstance(item, dict):
                    # A trusted tool/output schema may *describe* a credential
                    # field. Preserve its validators but redact literal values.
                    safe = _hide_schema_literals(redact_nested(item, secrets, schema=True, _depth=_depth + 1))
                elif schema and _properties and type(item) is bool:
                    safe = item
                else:
                    safe = CREDENTIAL
            else:
                safe = redact_nested(item, secrets, schema=schema, tax_field=sensitive,
                                     _depth=_depth + 1, _properties=schema and key == 'properties')
            result[redact_text(key, secrets)] = safe
        return result
    if isinstance(value, (list, tuple)):
        items = (redact_nested(item, secrets, schema=schema, tax_field=tax_field, _depth=_depth + 1) for item in value)
        return type(value)(items)
    if tax_field and type(value) in (int, str) and re.fullmatch(r'\d{10}', str(value).strip()):
        return TAX_ID
    if not isinstance(value, str):
        return value
    # HW3 supplies native objects and also JSON-serialized tool results/answer history.
    # Decode first so quoted keys, integer IDs and Unicode escapes retain their context.
    if value.lstrip().startswith(('{', '[')):
        try:
            data = json.loads(value)
        except RecursionError:
            return '[REDACTED_NESTED]'
        except ValueError:
            pass
        else:
            safe = redact_nested(data, secrets, tax_field=tax_field, _depth=_depth + 1)
            if safe != data:
                return json.dumps(safe, ensure_ascii=False, separators=(',', ':'))
    return redact_text(value, secrets)

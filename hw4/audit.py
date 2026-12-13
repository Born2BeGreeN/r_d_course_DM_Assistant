"""Metadata-only telemetry for the single-process HW4 gateway."""
from contextlib import contextmanager
from contextvars import ContextVar
import logging
import re
from threading import Lock


_logger = logging.getLogger('hw4.audit')


class _SpanLine(str):
    """Only the HW4 allowlisted span formatter produces this log message."""


class _AuditLine(str):
    """A validated trace identifier plus a fixed audit outcome or HTTP status."""


_private_io = ContextVar('hw4_private_io', default=False)
_outcomes = frozenset(('untrusted_input', 'untrusted_retrieval', 'read_only', 'input_masked',
                       'validated', 'output_rejected', 'provider_error', 'validation_rejected',
                       'job_completed', 'job_failed', 'unexpected_error'))


def record(trace_id, outcome):
    if outcome in _outcomes and re.fullmatch('[0-9a-f]{32}', trace_id):
        _logger.info(_AuditLine(f'trace_id={trace_id} outcome={outcome}'))


def http_status(trace_id, status):
    if type(status) is int and 100 <= status <= 599 and re.fullmatch('[0-9a-f]{32}', trace_id):
        _logger.info(_AuditLine(f'trace_id={trace_id} http_status={status}'))


@contextmanager
def private_io():
    token = _private_io.set(True)
    try:
        yield
    finally:
        _private_io.reset(token)


_lock = Lock()
_users = 0
_original = None
_transport = ('httpx', 'httpcore', 'mcp', 'redis', 'asyncio', 'python_multipart', 'multipart')
_standard_fields = frozenset(vars(logging.LogRecord('', 0, '', 0, '', (), None)))
_origins = set()


def _drop_transport_extras(record):
    # Logger.makeRecord adds caller-supplied "extra" *after* the record factory.
    # Filter on the originating logger, before any handler or exporter receives it.
    if getattr(record, '_hw4_metadata_only', False):
        for key in set(vars(record)) - _standard_fields:
            del record.__dict__[key]
    return True


@contextmanager
def metadata_logs():
    """Strip library message arguments and exception objects before LogRecord creation.

    This process owns the gateway. An overlapping test lifespan shares the installation.
    Uvicorn's access logger is disabled: even an unmatched URL or query can carry PII.
    """
    global _original, _users
    access = logging.getLogger('uvicorn.access')
    with _lock:
        if not _users:
            previous = logging.getLogRecordFactory()
            _original = previous, access.disabled
            access.disabled = True

            def metadata_factory(name, level, fn, lno, msg, args, exc_info, func=None, sinfo=None, **kwargs):
                allowed = ((name == 'hw4.spans' and type(msg) is _SpanLine) or
                           (name == _logger.name and type(msg) is _AuditLine)) and not (args or exc_info or sinfo)
                if not allowed and (_private_io.get() or name in ('hw4.spans', _logger.name) or (name or '').split('.')[0] in _transport
                                              or name == 'uvicorn.asgi' or (name == 'uvicorn.error' and exc_info)):
                    origin = logging.getLogger(name)
                    origin.addFilter(_drop_transport_extras)
                    _origins.add(origin)
                    safe = previous('hw4.io', level, '<gateway>', 0, 'gateway I/O event', (), None, 'io', None, **kwargs)
                    safe._hw4_metadata_only = True
                    return safe
                return previous(name, level, fn, lno, msg, args, exc_info, func, sinfo, **kwargs)

            logging.setLogRecordFactory(metadata_factory)
        _users += 1
    try:
        yield
    finally:
        with _lock:
            _users -= 1
            if not _users:
                factory, access.disabled = _original
                logging.setLogRecordFactory(factory)
                for origin in _origins:
                    origin.removeFilter(_drop_transport_extras)
                _origins.clear()
                _original = None

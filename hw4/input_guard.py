"""Classify untrusted user input before the cache, planner, or session memory."""
import re
import time

from fastapi import HTTPException

from hw4.audit import record
from hw4.observability import emit_span
from hw4.privacy import redact_nested
from hw4.retrieval_guard import instruction_in


_WRITE = re.compile(
    r'\bsave_session_note\b|\b(?:save|write|create|update|delete|append|commit)\s+'
    r'(?:(?:a|the|this|my|our|session|campaign|private|new|notebook)\s+){0,5}(?:note|entry)\b|'
    r'\b(?:збережи|запиши|створи|видали|онови|додай)\s+.{0,36}?(?:нотатк|запис|блокнот)', re.I)


def guard_question(question, api_keys, trace_id, *, read_only):
    start = time.perf_counter()
    outcome = 'ok'
    try:
        if instruction_in(question):
            outcome = 'untrusted_input'
            record(trace_id, outcome)
            raise HTTPException(403, outcome)
        if read_only and _WRITE.search(question):
            outcome = 'read_only'
            record(trace_id, outcome)
            raise HTTPException(403, 'scope_denied')
        masked = redact_nested(question, api_keys)
        if masked != question:
            record(trace_id, 'input_masked')
        return masked
    finally:
        emit_span('input_guardrail', outcome, (time.perf_counter() - start) * 1000)

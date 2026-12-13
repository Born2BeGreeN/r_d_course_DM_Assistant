"""One model-call seam; async HTTP adapters never enter the legacy thread path."""
import asyncio
from copy import deepcopy
from dataclasses import dataclass


@dataclass(frozen=True)
class ModelCall:
    messages: list
    tools: list
    max_output: int
    context: int
    timeout: float
    response_schema: dict | None = None


async def call_model(model, call):
    # Each provider owns this call's payload, never the runtime's mutable messages.
    call = deepcopy(call)
    if callable(getattr(model, 'achat', None)):
        return await model.achat(call)
    # Compatibility for existing CLI/eval adapters only. HTTP requires achat.
    model.response_schema = call.response_schema
    try:
        return await asyncio.to_thread(model.chat, call.messages, call.tools,
                                       call.max_output, call.context, call.timeout)
    finally:
        model.response_schema = None

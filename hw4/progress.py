"""Request-local observations. Only fixed stage names cross the provider boundary."""
from collections.abc import Callable
from contextlib import contextmanager
from contextvars import ContextVar
from dataclasses import dataclass
from typing import Literal

from hw4.observability import mark


Stage = Literal['model_started', 'first_model_content_token', 'model_finished']


@dataclass
class TurnProgress:
    emit: Callable[[Stage], None]
    has_content: bool = False

    def first_content(self):
        if not self.has_content:
            self.has_content = True
            mark('first_model_content_token')
            self.emit('first_model_content_token')


current_progress: ContextVar[TurnProgress | None] = ContextVar('turn_progress', default=None)


@contextmanager
def observe_progress(emit: Callable[[Stage], None]):
    token = current_progress.set(TurnProgress(emit))
    try:
        yield
    finally:
        current_progress.reset(token)

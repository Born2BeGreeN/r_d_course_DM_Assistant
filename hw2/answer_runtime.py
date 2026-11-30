"""Strict label-free boundary for a future held-out evaluation runner."""
from dataclasses import dataclass
from typing import Callable

FIELDS = {'document_id','adventure_group','source_type','version'}

@dataclass(frozen=True)
class RuntimeQuestion:
    question: str
    scope: dict[str,str]

    @classmethod
    def from_dict(cls, value):
        if not isinstance(value,dict) or set(value)!={'question','scope'}:
            raise ValueError('Runtime accepts only question and scope; labels are forbidden')
        if not isinstance(value['question'],str) or not value['question'].strip():
            raise ValueError('Question required')
        scope=value['scope']
        if not isinstance(scope,dict) or set(scope)-FIELDS or any(not isinstance(v,str) or not v for v in scope.values()):
            raise ValueError('Invalid explicit user scope')
        return cls(value['question'],dict(scope))


def invoke(request: RuntimeQuestion, generator: Callable | None = None):
    if type(request) is not RuntimeQuestion:
        raise TypeError('Pass a validated RuntimeQuestion, never an evaluation record')
    clean=RuntimeQuestion.from_dict(dict(question=request.question,scope=request.scope))
    if generator is None:
        from hw2.answer import run
        generator=run
    return generator(clean.question,dict(clean.scope))

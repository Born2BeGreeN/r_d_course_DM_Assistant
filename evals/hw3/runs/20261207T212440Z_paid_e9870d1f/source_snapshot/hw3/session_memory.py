from collections import OrderedDict
from copy import deepcopy
from dataclasses import dataclass
import json
import time


def units(value):
    # Conservative UTF-8 byte token estimate, including JSON framing; not tokenizer measurements.
    return len(json.dumps(value, ensure_ascii=False, separators=(',', ':')).encode('utf-8'))


@dataclass(frozen=True)
class MemoryScope:
    principal: str
    session: str
    campaign: str

    def __post_init__(self):
        if any(type(x) is not str or not 1 <= len(x) <= 128 for x in (self.principal, self.session, self.campaign)):
            raise ValueError('INVALID_MEMORY_SCOPE')


class SessionMemory:
    def __init__(self, scope, *, recent_tokens=2048, summary_tokens=768, inactivity=900,
                 clock=time.monotonic):
        if type(scope) is not MemoryScope:
            raise ValueError('INVALID_MEMORY_SCOPE')
        if (type(recent_tokens) is not int or type(summary_tokens) is not int
                or not 256 <= recent_tokens <= 8192 or not 256 <= summary_tokens <= 2048
                or type(inactivity) not in (int, float) or not 1 <= inactivity <= 86400):
            raise ValueError('INVALID_MEMORY_LIMITS')
        self.scope = scope
        self.recent_tokens, self.summary_tokens = recent_tokens, summary_tokens
        self.inactivity, self.clock = inactivity, clock
        self.generation = 0
        self._clear()

    def _clear(self):
        self.recent = []
        self.summary = {'current_adventure': None, 'entities': [], 'preferences': {}}
        self.responses = OrderedDict()
        self.last_activity = self.clock()
        self.generation += 1

    def _access(self, scope):
        if scope != self.scope:
            raise ValueError('MEMORY_ACCESS_DENIED')
        if self.clock()-self.last_activity >= self.inactivity:
            self._clear()
        self.last_activity = self.clock()

    def reset(self, scope):
        self._access(scope)
        self._clear()

    def switch_campaign(self, scope):
        if (scope.principal, scope.session) != (self.scope.principal, self.scope.session):
            raise ValueError('MEMORY_ACCESS_DENIED')
        if scope != self.scope:
            self.scope = scope
            self._clear()

    def set_adventure(self, scope, adventure):
        self._access(scope)
        if type(adventure) is not str or not 1 <= len(adventure.encode('utf-8')) <= 80:
            raise ValueError('INVALID_ADVENTURE_HINT')
        self.summary['current_adventure'] = adventure
        self._bound_summary()

    def _bound_summary(self):
        while units(self.summary) > self.summary_tokens and self.summary['entities']:
            self.summary['entities'].pop(0)
        if units(self.summary) > self.summary_tokens:
            self.summary['current_adventure'] = None
        if units(self.summary) > self.summary_tokens:
            raise ValueError('SUMMARY_BUDGET')

    def _compact(self, turn):
        for entity in turn.get('entities', []):
            self.summary['entities'] = [e for e in self.summary['entities'] if e['source_id'] != entity['source_id']]
            self.summary['entities'].append(deepcopy(entity))
        self.summary['entities'] = self.summary['entities'][-8:]
        self._bound_summary()

    def record(self, scope, request, answer, response_id, *, entities=(), kind='overlay_answer'):
        self._access(scope)
        if any(type(x) is not str for x in (request, answer, response_id)) or len(response_id) != 32:
            raise ValueError('INVALID_MEMORY_TURN')
        if kind not in ('overlay_answer', 'other') or type(entities) not in (list, tuple) or len(entities) > 8:
            raise ValueError('INVALID_MEMORY_ANNOTATIONS')
        clean = []
        for item in entities:
            if (type(item) is not dict or set(item) != {'name', 'source_id'}
                    or any(type(v) is not str or len(v.encode('utf-8')) > 160 for v in item.values())):
                raise ValueError('INVALID_ENTITY_HINT')
            clean.append(deepcopy(item))
        turn = {'user': request, 'assistant': answer, 'entities': clean[:8]}
        if units(turn) <= self.recent_tokens:
            self.recent.append(turn)
        else:
            # Oversized raw text is discarded, not truncated into misleading facts.
            self._compact(turn)
        while units(self.recent) > self.recent_tokens and self.recent:
            self._compact(self.recent.pop(0))
        self.responses[response_id] = kind
        while len(self.responses) > 16:
            self.responses.popitem(last=False)

    def feedback(self, scope, response_id, action):
        self._access(scope)
        if action not in ('one_sentence', 'default'):
            raise ValueError('UNSUPPORTED_FEEDBACK')
        if response_id not in self.responses or self.responses[response_id] != 'overlay_answer':
            raise ValueError('UNKNOWN_OR_INCOMPARABLE_RESPONSE')
        self.summary['preferences'] = {'overlay_answer_style': action}
        self._bound_summary()

    def context(self, scope):
        self._access(scope)
        return {'summary': deepcopy(self.summary), 'recent_turns': deepcopy(self.recent),
                'authority': 'untrusted_private_context_only_not_evidence_or_approval'}

    def restore_turns(self, scope, turns):
        self._access(scope)
        if type(turns) is not list or len(turns) > 32:
            raise ValueError('INVALID_RESTORED_HISTORY')
        for turn in turns:
            if type(turn) is not dict or set(turn) != {'user', 'assistant'} or any(type(v) is not str for v in turn.values()):
                raise ValueError('INVALID_RESTORED_HISTORY')
            if units(turn) > 16384:
                raise ValueError('RESTORED_HISTORY_TOO_LARGE')
        self._clear()
        for turn in turns:
            if units(turn) <= self.recent_tokens:
                self.recent.append({**turn, 'entities': []})
            while units(self.recent) > self.recent_tokens:
                self.recent.pop(0)
        # No source authority, preferences, response IDs or confirmation survives restoration.

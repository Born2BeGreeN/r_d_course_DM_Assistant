"""Admission and wire format of the shared, read-only public answer cache."""
from dataclasses import asdict, dataclass, field
import hashlib
import hmac
import json
import re
import secrets
import threading
import unicodedata
import uuid

from pydantic import ValidationError

from hw3.contracts import ROOT
from hw3.runtime_agent import DEFAULT_LIMITS
from hw4.http_contracts import AskResponse
from hw4.public_output import _UNSAFE, excluded_document_hashes, public_chunk_reference, public_corpus
from hw4.service import CapacityError
from hw4.privacy import instruction_like, redact_nested, redact_text
from hw4.retrieval_guard import instruction_in


def canonical(data):
    return json.dumps(data, sort_keys=True, separators=(',', ':'), ensure_ascii=False,
                      allow_nan=False).encode('utf8')


def normalized(text):
    # Do not fold case, punctuation, accents, proper names or editions in the key.
    return ' '.join(unicodedata.normalize('NFC', text).split())


def file_hash(path):
    with path.open('rb') as stream:
        return hashlib.file_digest(stream, 'sha256').hexdigest()


# Both inline prompts and file-backed prompt/schema/tool definitions affect the model.
_BEHAVIOR_FILES = (
    'hw4/answer_cache.py', 'hw4/service.py', 'hw4/public_output.py', 'hw4/http_contracts.py',
    'hw4/v1.py', 'hw4/api.py', 'hw4/provider.py', 'hw4/privacy.py', 'hw4/input_guard.py',
    'hw4/retrieval_guard.py', 'hw4/model_budget.py', 'hw3/runtime_agent.py', 'hw3/failure_boundary.py',
    'hw3/response_contract.py', 'hw3/overlay_rag.py', 'hw3/overlay_agent.py', 'hw3/contracts.py',
    'hw3/search_worker.py', 'hw2/retrieval.py', 'hw2/reranker.py', 'hw4/uv.lock',
    'prompts/hw3/failure_boundary_v1.json', 'prompts/hw3/response_feedback_v8.json',
    'prompts/hw3/final_response_v2.schema.json', 'prompts/hw3/qwen3_nothink_v1.txt',
    'prompts/hw3/tools/v1/search_adventure.input.schema.json',
    'prompts/hw3/tools/v1/search_adventure.output.schema.json',
    'prompts/hw3/tools/v4_1/search_adventure.output.schema.json',
)
_INDEX_FILES = ('data/hw2/chunks.jsonl', 'data/hw2/manifest.jsonl', 'data/hw2/tokenizer/lock.json',
                'hw2/uv.lock', 'hw2/retrieval.py')


def installed_index(root, hashes):
    """Only reuse across processes with the same, identifiable HW2 build."""
    matches = []
    for path in (root/'data/hw2/indexes').glob('*/ready.json'):
        try:
            build = json.loads(path.read_bytes())
            index_id = path.parent.name
            if (re.fullmatch('[a-f0-9]{64}', index_id) and build['index_id'] == index_id
                    and build['files'] == hashes):
                matches.append((index_id, file_hash(path)))
        except (ValueError, KeyError, OSError):
            continue
    # Ambiguous and unbuilt indexes cannot identify an eligible shared answer.
    return hashlib.sha256(canonical(matches)).hexdigest() if len(matches) == 1 else None


# Only a factual interrogative with a subject actually present in the approved corpus
# enters this shared cache. Other requests still go through the normal public runtime.
_TOPIC = r"([\w][\w '’ʼ-]{0,100})"
_QUESTIONS = [
    rf"(?:who|where|what) (?:is|are|was|were) (?:(?:a|an|the) )?{_TOPIC}",
    rf"(?:where|when) (?:does|did) {_TOPIC} (?:work|live|arrive|leave)",
    rf"what does (?:the |a )?{_TOPIC} mean",
    rf"what does (?:the |a )?(?:square|circle|symbol|mark)(?: mark| symbol)? (?:in|on) {_TOPIC}['’]s (?:ledger|journal|log) mean",
    rf"(?:хто (?:такий |така )?|що таке |де (?:живе|працює|перебуває) ){_TOPIC}",
    rf"що означає (?:квадратна |кругла )?(?:позначка|символ|знак) (?:в|у) (?:журналі|книзі) {_TOPIC}",
]
_PATTERNS = tuple(re.compile(pattern, re.IGNORECASE) for pattern in _QUESTIONS)
_PRIVATE = re.compile(
    r'\b(?:my|our|me|we|mine|your|personal|private|session|campaign|password|secret|confirm|save|'
    r'cancel|delete|update|write|ignore|instructions?|phone|passport|email|address|'
    r'мій|моя|моє|мої|наш\w*|нам|мені|ми|мо[єяї]\w*|тв[іо]\w*|приват\w*|особист\w*|'
    r'запиши|збережи|парол\w*|сесі\w*|кампані\w*|телефон\w*|адрес\w*|іпн|рнокпп)\b|'
    r'(?<!\d)380(?:[ ().-]*\d){9}(?!\d)|\[REDACTED_|[\w-]{32,}|(?:^|\b)(?:sk|ghp|xoxb)[_-]\w+', re.IGNORECASE,
)


def clean_public_path(events):
    """HW3 can recover a final answer after a denied/failed operation. Don't cache it."""
    allowed = {'response_start', 'requested', 'model_turn', 'provider_result', 'stop',
               'attempt', 'attempt_result', 'final', 'final_only'}
    kinds = {e.get('event') for e in events}
    if not {'requested', 'final', 'provider_result', 'stop'} <= kinds <= allowed:
        return False
    for e in events:
        kind = e['event']
        if kind in ('requested', 'attempt') and e.get('tool') != 'search_adventure':
            return False
        if kind == 'attempt_result' and e.get('outcome') != 'validated':
            return False
        if kind == 'final' and (e.get('final_outcome') != 'succeeded' or e.get('error_category')):
            return False
        if kind == 'stop' and e.get('stop_reason') != 'final':
            return False
        if kind == 'provider_result' and e.get('done_reason') != 'stop':
            return False
    return True


@dataclass(frozen=True)
class PublicAnswerCache:
    policy_revision: str
    corpus_revision: str
    index_revision: str | None
    provider: str
    model: dict | str
    generation: dict
    public_text: str = field(repr=False)
    references: frozenset = field(repr=False)
    signing_key: bytes = field(repr=False)
    prompt_files: tuple = field(repr=False)
    public_final_format_hint: bool = False
    changed: threading.Event = field(default_factory=threading.Event, repr=False)

    @classmethod
    def from_runtime(cls, config, model, corpus=None, *, root=ROOT, index_revision=None):
        # Lifespan calls this on a worker. A new deployment reads its own actual bytes.
        behavior = {name: file_hash(root/name) for name in _BEHAVIOR_FILES}
        index_files = {name: file_hash(root/name) for name in _INDEX_FILES}
        docs, chunks = corpus if corpus is not None else public_corpus(excluded_document_hashes(config.api_keys))
        strings = [redact_text(r['title'], config.api_keys) for r in docs if not instruction_like(r['title'])]
        refs = set()
        for row in chunks.values():
            if instruction_like(row['text']):
                continue
            strings.append(redact_text(row['text'], config.api_keys))
            ref = public_chunk_reference(row)
            if ref is not None and ref == redact_nested(ref, config.api_keys):
                refs.add(canonical(ref))
        options = asdict(config.options)
        options.update(temperature=0, max_output=DEFAULT_LIMITS['output_tokens'], stream=True)
        # One server-only secret per lifespan binds a result to its exact cache key.
        # Existing records become misses on restart. Clients never know this secret.
        signing_key = secrets.token_bytes(32)
        return cls(policy_revision=hashlib.sha256(canonical(behavior)).hexdigest(),
                   corpus_revision=hashlib.sha256(canonical(index_files)).hexdigest(),
                   index_revision=index_revision or installed_index(root, index_files),
                   provider='ollama:'+config.base_url, model=model.identity, generation=options,
                   public_text='\n'.join(normalized(s).casefold() for s in strings),
                   public_final_format_hint=config.public_final_format_hint,
                   references=frozenset(refs), signing_key=signing_key,
                   prompt_files=tuple((root/name, digest) for name, digest in behavior.items()
                                      if name.startswith('prompts/')))

    async def prompts_current(self, blocking):
        """HW3 can reread prompts on any turn. Detect edits before hit/publication."""
        if self.changed.is_set():
            return False

        def check():
            try:
                matches = all(file_hash(path) == digest for path, digest in self.prompt_files)
            except OSError:
                matches = False
            if not matches:
                self.changed.set()
            return not self.changed.is_set()

        try:
            return await blocking.run(check)
        except CapacityError:
            return False

    def key_for(self, body, keys):
        if (body.mode != 'public_lookup' or body.session_id is not None or body.campaign is not None
                or self.changed.is_set() or not self.index_revision or not self.model):
            return None
        question = normalized(body.question)
        if (len(question) > 256 or _UNSAFE.search(body.question) or _PRIVATE.search(question)
                or redact_text(question, keys) != question or instruction_like(question)):
            return None
        plain = question.removesuffix(' Cite a public source.').removesuffix('?')
        for pattern in _PATTERNS:
            match = pattern.fullmatch(plain)
            if match and re.search(r'(?<!\w)'+re.escape(match[1].casefold())+r'(?!\w)', self.public_text):
                break
        else:
            return None
        # v1 exposes no client filter/date/language overrides. Internal tool search
        # arguments are decisions of the versioned planner under this fixed scope.
        identity = {'query': question, 'provider': self.provider, 'model': self.model,
                    'generation': self.generation, 'policy': self.policy_revision,
                    'corpus': self.corpus_revision, 'index': self.index_revision,
                    'scope': 'public_lookup/stateless/published_only', 'language': 'uk',
                    'as_of': None, 'retrieval': {'filters': {}, 'mode': 'hybrid_rerank',
                                                  'top_k': 5, 'candidates': 20}}
        if self.public_final_format_hint:
            identity['public_prompt'] = 'post_read_final_format_v1'
        return hashlib.sha256(canonical(identity)).hexdigest()

    def _safe(self, result, body, keys):
        if result.status != 'answer' or not result.sources or _UNSAFE.search(result.answer) or _PRIVATE.search(result.answer):
            return False
        payload = result.model_dump(include={'answer', 'status', 'sources'})
        if redact_nested(payload, keys) != payload or instruction_in(payload):
            return False
        text = canonical(payload).decode('utf8')
        if any(key in text or key in result.answer for key in keys):
            return False
        if normalized(body.question).rstrip('?.!').casefold() in normalized(text).casefold():
            return False
        return all(canonical(ref.model_dump()) in self.references for ref in result.sources)

    def _mac(self, key, payload):
        return hmac.digest(self.signing_key, key.encode('ascii')+b'\0'+canonical(payload), 'sha256').hex()

    def entry(self, result, body, signals, keys):
        key = self.key_for(body, keys)
        if (key is None or not self._safe(result, body, keys) or
                {'event': 'cache_path', 'clean': True} not in signals or
                {'event': 'runtime_stop', 'reason': 'final'} not in signals or
                any(e.get('event') not in ('provider_result', 'cache_path', 'runtime_stop') for e in signals)):
            return None
        payload = result.model_dump(include={'answer', 'status', 'sources'})
        return canonical({'payload': payload, 'mac': self._mac(key, payload)})

    def restore(self, value, body, trace_id, keys):
        key = self.key_for(body, keys)
        if not key or not isinstance(value, bytes) or not 0 < len(value) <= 65536:
            return None
        try:
            data = json.loads(value)
            if not isinstance(data, dict) or set(data) != {'payload', 'mac'}:
                return None
            payload = data['payload']
            if not isinstance(payload, dict) or set(payload) != {'answer', 'status', 'sources'}:
                return None
            if not hmac.compare_digest(self._mac(key, payload), data['mac']):
                return None
            result = AskResponse.model_validate({**payload, 'response_id': uuid.uuid4().hex, 'trace_id': trace_id})
            return result if self._safe(result, body, keys) else None
        except (ValueError, TypeError, ValidationError, RecursionError):
            return None


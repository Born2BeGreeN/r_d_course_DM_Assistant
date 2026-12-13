"""Turn-local source checks and the only publication projection for v1 asks."""
from functools import lru_cache
import hashlib
import json
import re

from hw3.contracts import ROOT
from hw4.privacy import redact_nested


def projected_chunk(row):
    # Unsupported identifiers or locators cannot be rewritten into a valid
    # citation. Mask the whole passage before slicing excerpts or caching it.
    metadata = {k: v for k, v in row.items() if k != 'text'}
    if redact_nested(metadata) != metadata:
        return None
    return {**metadata, 'text': redact_nested(row['text'])}


def document_hash(document_id):
    return hashlib.sha256(document_id.encode('utf8')).hexdigest()


def _approved_rows(name):
    with (ROOT/'data/hw2'/name).open(encoding='utf8') as stream:
        for line in stream:
            row = json.loads(line)
            if row['public_index_eligible'] is True and row['publication_status'] == 'approved':
                yield row


@lru_cache(maxsize=1)
def public_document_hashes():
    return frozenset(document_hash(row['document_id']) for row in _approved_rows('manifest.jsonl'))


def excluded_document_hashes(secrets):
    # Even when a configured key coincides with public text, keep only document
    # digests in the process-wide cache key and child environment.
    encoded = tuple(json.dumps(s, ensure_ascii=False)[1:-1] for s in secrets if s)
    excluded = set()
    if encoded:
        for name in ('manifest.jsonl', 'chunks.jsonl'):
            for row in _approved_rows(name):
                blob = json.dumps(row, ensure_ascii=False)
                if any(key in blob for key in encoded):
                    excluded.add(document_hash(row['document_id']))
    return frozenset(excluded)


@lru_cache(maxsize=4)
def public_corpus(excluded=frozenset()):
    """Preproject immutable HW2 chunks before caching. Call on a worker at startup."""
    docs = [r for r in _approved_rows('manifest.jsonl') if document_hash(r['document_id']) not in excluded]
    approved = {(r['document_id'], r['raw_sha256'], r['normalized_sha256']) for r in docs}
    fields = ('document_id', 'title', 'version', 'adventure_group', 'source_type')
    catalog = [{k: r[k] for k in fields} for r in docs]
    catalog = tuple(info for info in catalog if info == redact_nested(info))
    chunks = {r['chunk_id']: safe for r in _approved_rows('chunks.jsonl')
              if (r['document_id'], r['raw_sha256'], r['normalized_sha256']) in approved
              and (safe := projected_chunk(r)) is not None}
    return catalog, chunks


def published_source(row, chunks=None):
    """Reconstruct the citation from the published chunk, excluding host paths."""
    eid = row.get('evidence_id', '')
    if row.get('kind') != 'published_hw2' or not eid.startswith('published:'):
        return None
    if chunks is None:
        chunks = public_corpus()[1]
    chunk = chunks.get(eid.removeprefix('published:'))
    if not chunk or (row.get('document_id'), row.get('edition'), row.get('title')) != (
            chunk['document_id'], chunk['version'], chunk['title']):
        return None
    # Match the exact approved privacy projection presented by the HW4
    # retrieval worker, including the planner's shorter evidence alias view.
    expected = chunk['text'][:2400]
    if row.get('spans') not in ([expected], [expected[:900]]):
        return None
    sections = [{'section': s['section'], 'anchor': s['anchor']} for s in chunk['sections']]
    if row.get('locator') != {'source_path': chunk['locator'], 'source_type': chunk['source_type'],
                              'pages': chunk['pages'], 'sections': sections}:
        return None
    return public_chunk_reference(chunk)


def public_chunk_reference(chunk):
    """The same locator policy applies to fresh results and stored public answers."""
    section = next((s for s in chunk['sections'] if s['anchor'] or s['section'] not in ('', 'Document')), {})
    if not chunk['pages'] and not section:
        return None
    return {'document_id': chunk['document_id'], 'version': chunk['version'], 'pages': list(chunk['pages']),
            'section': section.get('section'), 'anchor': section.get('anchor')}


_UNSAFE = re.compile(
    r'[{}<>\x00-\x08\x0b\x0c\x0e-\x1f\x7f]|\x60\x60\x60|'
    r'\b(?:memory_before|seen_excerpts|tool_calls?|private_receipt|payload_sha256|'
    r'hw4_api_keys_json|authorization|api[_ -]?key|signing[_ -]?key|chain.of.thought)\b|'
    r'(?:[a-z]:[\\/]|file://|https?://|/home/|/tmp/|/mnt/|data[/\\]hw2[/\\]|\.sqlite3\b)|'
    r'[\w.+-]+@[\w.-]+\.[a-z]{2,}|\bBearer\s+\S+|-----BEGIN [A-Z ]*PRIVATE KEY-----|'
    r'\b(?:preview_token|signing_key|access_token|dispatch_envelope)\b|'
    r'^\s*\[|^\s*(?:analysis|reasoning|thinking|міркування)\s*:', re.I | re.M)

_MESSAGES = {
    'denied': 'Ця дія недоступна.',
    'abstain': 'Недостатньо перевірених джерел для відповіді.',
    'clarify': 'Уточніть, будь ласка, запит.',
}
_GREETINGS = {'привіт', 'вітаю', 'добрий день', 'добрий вечір', 'hello', 'hi',
              'чим ти можеш допомогти', 'привіт! чим ти можеш допомогти'}


def project_answer(result, question, campaign, *, public, chunks=None):
    """The planner already resolved aliases, scoped the ledger and checked quoted text."""
    status, answer = result['status'], result['answer']
    sources = []
    seen = {r['evidence_id']: r for r in result['seen']}
    for row in result['citations']:
        source = None
        if row == seen.get(row['evidence_id']) and row.get('scope') == campaign and row.get('spans'):
            source = published_source(row, chunks)
            if not public and row['kind'] in ('synthetic_overlay', 'private_notebook'):
                source = {'document_id': row['document_id'], 'pages': [], 'version': None,
                          'section': row['locator'].get('section'), 'anchor': row['locator'].get('anchor')}
        if source is None or any(_UNSAFE.search(v) for v in source.values() if isinstance(v, str)):
            status, sources = 'abstain', []
            break
        if source not in sources:
            sources.append(source)
    if status == 'answer' and not sources:
        # A source-free response can only deliver the host's fixed greeting.
        if question.strip().casefold().rstrip(' .!?') in _GREETINGS:
            answer = 'Вітаю! Можу допомогти знайти відповідь за джерелами пригоди.'
        else:
            status = 'abstain'
    if _UNSAFE.search(answer) or status not in ('answer', *_MESSAGES):
        status, sources = 'abstain', []
    if public and status == 'abstain':
        answer = 'Відповідь невідома. Для неї бракує перевірених джерел.'
    elif status in _MESSAGES:
        answer = _MESSAGES[status]
    return {'status': status, 'answer': answer, 'sources': sources, 'response_id': result['response_id']}

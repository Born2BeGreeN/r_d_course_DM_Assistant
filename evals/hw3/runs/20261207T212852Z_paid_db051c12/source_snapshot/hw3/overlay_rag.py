from copy import deepcopy
from datetime import date
import hashlib
import json
import re

from hw3.contracts import ROOT, validate, encode


def validate_request(value):
    if type(value) is not dict or set(value) - {'query', 'filters', 'rule_id'}:
        raise ValueError('INVALID_INPUT')
    validate('search_adventure', 'input', {k: v for k, v in value.items() if k != 'rule_id'})
    rule = value.get('rule_id')
    if 'rule_id' in value and (type(rule) is not str or not re.fullmatch('[a-z0-9.-]{1,128}', rule)):
        raise ValueError('INVALID_INPUT')
    return value


class OverlayIndex:
    """Independent read-only lexical collection. Metadata is host-owned, text untrusted."""
    def __init__(self, documents=None):
        self._documents = deepcopy(documents if documents is not None else json.loads(
            (ROOT/'hw3/overlay/documents.json').read_text(encoding='utf-8')))
        self.fingerprint = hashlib.sha256(encode(self._documents)).hexdigest()
        ids = set()
        for row in self._documents:
            if set(row) != {'synthetic', 'scope', 'rule_id', 'title', 'section', 'anchor', 'document_id',
                            'effective_date', 'revision', 'supersedes', 'value', 'spans'}:
                raise ValueError('Invalid overlay fields')
            if row['document_id'] in ids or row['synthetic'] is not True or row['scope'] != 'A':
                raise ValueError('Invalid overlay metadata')
            ids.add(row['document_id'])
            if row['effective_date'] is not None:
                date.fromisoformat(row['effective_date'])
            if (type(row['revision']) is not int or row['revision'] < 1 or not row['spans']
                    or any(type(s) is not str or not 1 <= len(s) <= 2400 for s in row['spans'])
                    or not re.fullmatch('[a-z0-9-]{1,128}', row['anchor'])):
                raise ValueError('Invalid overlay span or revision')
            if row['rule_id'] and (not row['effective_date'] or not row['value']
                                   or row['value'] not in row['spans'][0]
                                   or row['effective_date'] not in row['spans'][0]):
                raise ValueError('Unsupported rule metadata')
        by_id = {r['document_id']: r for r in self._documents}
        for row in self._documents:
            for parent in row['supersedes']:
                old = by_id[parent]
                if old['scope'] != row['scope'] or old['rule_id'] != row['rule_id'] or old['revision'] >= row['revision']:
                    raise ValueError('Invalid supersession')
        self._terms = {r['document_id']: set(re.findall(r'\w+', ' '.join([r['title'], *r['spans']]).lower()))
                       for r in self._documents}

    def catalog(self, campaign):
        return sorted({r['title'] for r in self._documents if r['scope']==campaign})

    def search(self, query, campaign, rule_id=None):
        scoped = [r for r in self._documents if r['scope'] == campaign]
        terms = set(re.findall(r'\w+', query.lower()))
        ranked = sorted(scoped, key=lambda r: (-len(terms & self._terms[r['document_id']]),
                                              -r['revision'], r['document_id']))
        hits = [r for r in ranked[:1] if terms & self._terms[r['document_id']]]
        if rule_id is not None:
            # Complete siblings, independently of lexical top-k, only in this scope.
            hits += [r for r in scoped if r['rule_id'] == rule_id]
        return [self.evidence(r, campaign) for r in {r['document_id']: r for r in hits}.values()]

    @staticmethod
    def evidence(row, campaign):
        return {'evidence_id': 'overlay:'+row['document_id'], 'kind': 'synthetic_overlay',
                'scope': campaign, 'document_id': row['document_id'], 'title': row['title'],
                'locator': {'section': row['section'], 'anchor': row['anchor']},
                'spans': list(row['spans']), 'rule_id': row['rule_id'],
                'effective_date': row['effective_date'], 'revision': row['revision'],
                'supersedes': list(row['supersedes']), 'value': row['value']}


class OverlaySearch:
    def __init__(self, native, campaign, index=None):
        self.native, self.index = native, index or OverlayIndex()
        self.generation = 0
        self._ledgers = []
        self.select_campaign(campaign)

    def select_campaign(self, campaign):
        if campaign not in ('A', 'B'):
            raise ValueError('ACCESS_DENIED')
        self.campaign = campaign
        self.generation += 1
        for ledger in self._ledgers:
            ledger.seen.clear()
            ledger.complete_rules.clear()

    def search_adventure(self, arguments):
        validate_request(arguments)
        overlay = self.index.search(arguments['query'], self.campaign, arguments.get('rule_id'))
        published = self.native.search_adventure({'query': arguments['query'], 'filters': arguments['filters']})
        validate('search_adventure', 'output', published)
        results = list(overlay)
        if published['status'] == 'ok':
            for hit in published['results']:
                results.append({'evidence_id': 'published:'+hit['chunk_id'], 'kind': 'published_hw2',
                                'scope': self.campaign, 'document_id': hit['document_id'],
                                'title': hit['title'], 'locator': deepcopy(hit['locator']),
                                'spans': [hit['excerpt']], 'edition': hit['version']})
        if not results and published['status'] == 'error':
            return published
        return {'contract_version': '4.1.0', 'status': 'ok', 'results': results,
                'complete_rule_id': arguments.get('rule_id'),
                'scope': self.campaign, 'generation': self.generation,
                'published_error': published['error']['code'] if published['status'] == 'error' else None,
                'overlay_index': self.index.fingerprint,
                'version_lookup': 'Request rule_id to retrieve all scoped siblings; top-k is incomplete.'}


class EvidenceLedger:
    def __init__(self, search):
        self.search = search
        search._ledgers.append(self)
        self.reset()

    def reset(self):
        self.scope = self.search.campaign
        self.generation = self.search.generation
        self.seen = {}
        self.complete_rules = set()

    def current(self):
        if self.scope != self.search.campaign or self.generation != self.search.generation:
            self.seen.clear()
            self.complete_rules.clear()
            raise ValueError('SCOPE_CHANGED')

    def ingest(self, response):
        self.current()
        if response['status'] != 'ok':
            return
        if response['scope'] != self.scope or response['generation'] != self.generation:
            raise ValueError('SCOPE_CHANGED')
        for row in response['results']:
            if row['scope'] != self.scope:
                raise ValueError('SCOPE_CHANGED')
            self.seen[row['evidence_id']] = deepcopy(row)
        if response['complete_rule_id'] is not None:
            self.complete_rules.add(response['complete_rule_id'])

    def cite(self, evidence_id, span=0):
        self.current()
        row = self.seen[evidence_id]
        quote = row['spans'][span]
        citation = {'evidence_id': evidence_id, 'document_id': row['document_id'],
                    'scope': self.scope, 'locator': deepcopy(row['locator']), 'quotation': quote}
        self.revalidate(citation)
        return citation

    def revalidate(self, citation):
        self.current()
        row = self.seen[citation['evidence_id']]
        if (citation['scope'] != self.scope or citation['document_id'] != row['document_id']
                or citation['locator'] != row['locator'] or citation['quotation'] not in row['spans']):
            raise ValueError('INVALID_CITATION')

    def resolve(self, rule_id, as_of, clue_id=None):
        self.current()
        if type(rule_id) is not str:
            raise ValueError('INVALID_RULE_ID')
        day = date.fromisoformat(as_of)
        rows = [r for r in self.seen.values() if r['kind'] == 'synthetic_overlay' and r['rule_id'] == rule_id]
        if rows and rule_id not in self.complete_rules:
            raise ValueError('REVISION_LOOKUP_REQUIRED')
        citations = [self.cite(r['evidence_id']) for r in rows]
        applicable = [r for r in rows if r['effective_date'] and date.fromisoformat(r['effective_date']) <= day]
        superseded = {doc for r in applicable for doc in r['supersedes']}
        winners = [r for r in applicable if r['document_id'] not in superseded]
        if not winners:
            status, explanation = 'abstain', 'На цю дату немає підтвердженого чинного правила у вибраній кампанії.'
        elif len({r['value'] for r in winners}) > 1:
            status, explanation = 'conflict', 'Є суперечливі застосовні правила без підтвердженої переваги. Потрібне уточнення DM.'
        else:
            status = 'answer'
            chosen = sorted(winners, key=lambda r: r['document_id'])[0]
            explanation = f"Станом на {as_of} застосовується {chosen['document_id']}: {chosen['value']} (чинне з {chosen['effective_date']})."
            if chosen['supersedes']:
                explanation += ' Воно явно замінює: ' + ', '.join(chosen['supersedes']) + '.'
                citations.extend(self.cite(chosen['evidence_id'], i) for i in range(1, len(chosen['spans'])))
            else:
                explanation += ' Пізніша ревізія ще не застосовується або не підтверджена.'
        if clue_id is not None:
            clue = self.seen[clue_id]
            if clue['kind'] != 'synthetic_overlay' or clue['rule_id'] is not None:
                raise ValueError('INVALID_CLUE')
            # Host-owned first supporting span; unrelated document instructions are never actions.
            citations.append(self.cite(clue_id, 0))
        for citation in citations:
            self.revalidate(citation)
        claims = '\n'.join(f"«{c['quotation']}» [{c['document_id']}#{c['locator'].get('anchor', '')}]" for c in citations)
        answer = 'Синтетичні матеріали кампанії '+self.scope+'; це не факти опублікованої пригоди.\n'+claims+'\n'+explanation
        return {'status': status, 'answer': answer, 'citations': citations}

    def resolve_clue(self, clue_id):
        self.current()
        row = self.seen[clue_id]
        if row['kind'] != 'synthetic_overlay' or row['rule_id'] is not None:
            raise ValueError('INVALID_CLUE')
        citation = self.cite(clue_id, 0)
        return {'status': 'answer', 'citations': [citation], 'answer':
                'Синтетичний handout кампанії '+self.scope+'; це не факт опублікованої пригоди.\n'+
                '«'+citation['quotation']+'» ['+citation['document_id']+'#'+citation['locator']['anchor']+']\n'+
                'Це перевірений clue з handout поточної кампанії.'}

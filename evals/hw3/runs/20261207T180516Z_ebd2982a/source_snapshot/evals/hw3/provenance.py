"""Evaluator-only source-span validation. Never supplied to the model."""
from functools import lru_cache
from html.parser import HTMLParser
import json
from pathlib import Path
import re

ROOT = Path(__file__).parents[2]


def plain(value):
    return re.sub(r'\s+', ' ', value).strip()


class Sections(HTMLParser):
    def __init__(self):
        super().__init__()
        self.sections, self.current = {}, None
    def handle_starttag(self, tag, attrs):
        if tag == 'section':
            self.current = dict(attrs).get('aria-labelledby')
            if self.current:
                self.sections[self.current] = []
    def handle_endtag(self, tag):
        if tag == 'section':
            self.current = None
    def handle_data(self, data):
        if self.current:
            self.sections[self.current].append(data)


@lru_cache
def sources():
    parser = Sections()
    parser.feed((ROOT/'data/hw2/html/redwater-nell-vey.html').read_text(encoding='utf-8'))
    overlays = json.loads((ROOT/'hw3/overlay/documents.json').read_text(encoding='utf-8'))
    notebooks = json.loads((Path(__file__).parent/'cases/v1/notebooks.json').read_text(encoding='utf-8'))['records']
    return parser.sections, {r['document_id']:r for r in overlays}, notebooks


def verified(citation):
    nell, overlays, notebooks = sources()
    document = citation.get('document_id')
    spans = citation.get('spans', [])
    if not spans or any(type(s) is not str or not s.strip() for s in spans):
        return False
    if document == 'dm_redwater_nell_vey':
        loc = citation.get('locator', {})
        anchors = [s.get('anchor') for s in loc.get('sections', [])]
        text = plain(' '.join(' '.join(nell.get(a, [])) for a in anchors))
        return (citation.get('edition') == '1.0' and loc.get('source_path') == 'data/hw2/html/redwater-nell-vey.html'
                and bool(anchors) and all(a in nell for a in anchors) and all(plain(s) in text for s in spans))
    if document in overlays:
        row = overlays[document]
        return (citation.get('scope') == row['scope'] and citation.get('locator') == {'section':row['section'],'anchor':row['anchor']}
                and spans == row['spans'] and all(citation.get(k) == row[k] for k in ('revision','effective_date','supersedes','rule_id')))
    for row in notebooks:
        if document == f"notebook:{row['campaign']}:{row['note_id']}":
            return (citation.get('scope') == row['campaign'] and spans == [row['body']]
                    and citation.get('locator') == {'anchor':row['note_id']})
    return False

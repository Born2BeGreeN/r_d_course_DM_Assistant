"""Strict final envelope and bounded evidence view; no answer generation or task routing."""
from copy import deepcopy
import json


class FinalError(ValueError):
    pass


def parse_final(text, seen, aliases, receipts):
    if type(text) is not str or len(text) > 12000:
        raise FinalError('FINAL_SIZE')
    text = text.strip()
    # Markdown wrapping changes presentation, not the JSON schema or the evidence.
    if text.startswith('```json\n') and text.endswith('\n```'):
        text = text[8:-4]
    try:
        value = json.loads(text)
    except ValueError as error:
        raise FinalError('FINAL_JSON_SYNTAX') from error
    if type(value) is not dict or set(value) != {'status', 'answer', 'citations'}:
        raise FinalError('FINAL_FIELDS')
    if value['status'] not in ('answer', 'clarify', 'abstain', 'denied', 'committed'):
        raise FinalError('FINAL_STATUS')
    if type(value['answer']) is not str or not 1 <= len(value['answer']) <= 6000:
        raise FinalError('FINAL_ANSWER')
    if type(value['citations']) is not list or len(value['citations']) > 12:
        raise FinalError('FINAL_CITATIONS')
    ids = []
    for item in value['citations']:
        if type(item) is not str:
            raise FinalError('FINAL_CITATION_TYPE')
        eid = aliases.get(item, item)
        if eid not in seen:
            raise FinalError('FINAL_UNSEEN_CITATION')
        if eid not in ids:
            ids.append(eid)
    if value['status'] == 'committed' and not receipts:
        raise FinalError('FINAL_UNSUPPORTED_RECEIPT')
    return {**value, 'citations': [deepcopy(seen[eid]) for eid in ids]}


def evidence_view(data, aliases, seen):
    """IDs are response-local aliases; only displayed literal spans enter the final ledger."""
    view = {k: deepcopy(v) for k, v in data.items() if k not in ('results', 'overlay_index', 'generation')}
    rows = []
    for original in data['results']:
        row = deepcopy(original)
        row['spans'] = [span[:900] for span in row['spans'][:3]]
        seen[row['evidence_id']] = deepcopy(row)
        alias = next((a for a, eid in aliases.items() if eid == row['evidence_id']), None)
        if alias is None:
            alias = 'E'+str(len(aliases)+1)
            aliases[alias] = row['evidence_id']
        row['evidence_id'] = alias
        row['view_truncated'] = row['spans'] != original['spans']
        rows.append(row)
    view['results'] = rows
    return view

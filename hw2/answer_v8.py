"""v7 generation plus a deterministic assertion-shape guard, never entailment."""
from copy import deepcopy
import re
from hw2 import answer_v7
from hw2.answer import REFUSAL

EVIDENCE_CAP=4000


def assertive_shape(text,source):
    # Preserve complete sentences/clauses and recoverable list/table rows.
    # Plain headings and truncated prose are not standalone factual assertions.
    if re.search(r'[.!?;]["”’\)]*$',text.strip()):return True
    if re.match(r'^\s*(?:[-*•]|\d+[.)])\s+',text):return True
    if '|' in text:
        block=next((b for b in source.split('\n\n') if text in b),'')
        lines=[s.strip() for s in block.splitlines() if '|' in s]
        return len(lines)>1 and text.strip() in lines[1:]
    return False


def enforce(result):
    result=deepcopy(result);result['answer_version']='v8';result['shape_rejected_claims']=[]
    if result.get('execution_error') or not result['claims']:return result
    source={r['chunk_id']:r['text'] for r in result['packed_context']};kept=[]
    for claim in result['claims']:
        if assertive_shape(claim['text'],source[claim['chunk_id']]):kept.append(claim)
        else:result['shape_rejected_claims'].append(dict(claim=claim,reason='Heading/header or incomplete prose; no reconstruction'))
    result['claims']=kept
    if kept:
        result['answer']='За документом:\n'+'\n'.join(f'«{c["text"]}» [{c["chunk_id"]}]' for c in kept)
    else:result.update(decision='insufficient_evidence',answer=REFUSAL,reason='no_assertive_claims')
    return result


def answer(question,rows,filters,provider):
    answer_v7.EVIDENCE_CAP=EVIDENCE_CAP
    return enforce(answer_v7.answer(question,rows,filters,provider))

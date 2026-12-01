"""Bounded multi-part evidence selection, independent of evaluation references."""
import re
from typing import Literal
from pydantic import Field,create_model
from hw2.answer import Strict,Claim,REFUSAL,record,validate_claims,ROOT
from hw2.retrieval import encoded,scope
from hw2.contracts import request

EVIDENCE_CAP=4000  # UTF-8 bytes, not a claim of 4000 tokenizer tokens.
MAX_CLAIMS=6

class Plan(Strict):
    parts:list[str]=Field(min_length=1,max_length=3)

class Verification(Strict):
    reason:str=Field(max_length=300)
    supported:bool
    relevant:bool
    atomic:bool
    names_preserved:bool

class Response(Strict):
    decision:Literal['answered','insufficient_evidence']
    claims:list[Claim]=Field(max_length=MAX_CLAIMS)


def prompt(name):return (ROOT/f'prompts/hw2/{name}_v6.txt').read_text(encoding='utf-8-sig')


def spans(rows):
    result=[]
    for row in rows:
        # Blank lines delimit paragraphs. Preserve wrapped PDF sentences verbatim;
        # table/list lines remain units with their original row/header text.
        for block in re.finditer(r'[^\n]+(?:\n(?!\n)[^\n]+)*',row['text']):
            text=block.group()
            pattern=r'[^\n]+' if '|' in text or re.search(r'(?m)^\s*[-*•]\s',text) else r'.+?(?:[.!?;](?=\s|$)|$)'
            for match in re.finditer(pattern,text,re.DOTALL):
                raw=match.group();quote=raw.strip()
                if not 8<=len(quote)<=500:continue
                start=block.start()+match.start()+len(raw)-len(raw.lstrip())
                result.append(dict(span_id=f's{len(result)+1}',chunk_id=row['chunk_id'],start=start,end=start+len(quote),text=quote))
    return result


def selection_schema(catalog):
    options=Literal.__getitem__(tuple(s['span_id'] for s in catalog))
    return create_model('SelectionV6',__base__=Strict,
        reason=(str,Field(max_length=300)),span_ids=(list[options],Field(max_length=2)))


def selection_payload(question,part,rows,catalog):
    source={r['chunk_id']:i for i,r in enumerate(rows)}
    return dict(question=question,part=part,
        sources=[dict(source=i,title=r['title'],version=r['version']) for i,r in enumerate(rows)],
        spans=[[s['span_id'],source[s['chunk_id']],s['text']] for s in catalog])


def bound(system,payload,schema):
    return len(system.encode())+len(encoded(payload))+len(encoded(schema.model_json_schema()))+512+768


def fits(question,rows):
    plan=bound(prompt('plan'),dict(question=question,untrusted_evidence=[record(r) for r in rows]),Plan)
    catalog=spans(rows)
    # Up to 240 UTF-8 bytes per generated part; checked before use.
    selection=bound(prompt('select'),selection_payload(question,'x'*240,rows,catalog),selection_schema(catalog)) if catalog else 0
    return max(plan,selection),dict(plan_total_bound=plan,selection_total_bound=selection)


def pack(question,rows,filters):
    if scope(rows,filters)!=rows:raise ValueError('Cross-scope or conflicting-version candidate')
    included=[];skips=[];aliases=[]
    for row in rows:
        same=lambda r:r['document_id']==row['document_id'] and r['raw_sha256']==row['raw_sha256']
        container=next((r for r in included if same(r) and r['start']<=row['start'] and r['end']>=row['end']),None)
        if container:
            aliases.append(dict(chunk_id=row['chunk_id'],represented_by=container['chunk_id']))
            skips.append(dict(chunk_id=row['chunk_id'],reason='contained_span'));continue
        contained=[r for r in included if same(r) and row['start']<=r['start'] and row['end']>=r['end']]
        proposed=[r for r in included if r not in contained]+[row]
        evidence=len(encoded([record(r) for r in proposed]));total,details=fits(question,proposed)
        if evidence>EVIDENCE_CAP or total>8192:
            skips.append(dict(chunk_id=row['chunk_id'],reason='evidence_cap' if evidence>EVIDENCE_CAP else 'window_overflow',
                              proposed_evidence_upper_bound=evidence,**details));continue
        aliases.extend(dict(chunk_id=r['chunk_id'],represented_by=row['chunk_id']) for r in contained)
        included=proposed
    total,details=fits(question,included)
    if total>8192:raise ValueError('Question/instructions/schema exceed context budget')
    return included,dict(included_ids=[r['chunk_id'] for r in included],skips=skips,aliases=aliases,
        evidence_cap=EVIDENCE_CAP,evidence_upper_bound=len(encoded([record(r) for r in included])),
        window=8192,output_reserved=768,**details,estimator='UTF-8 byte upper bound + 512 framing; actual stage payload/schema checked before every call')


def answer(question,rows,filters,provider):
    packed,packing=pack(question,rows,filters)
    report=dict(question=question,filters=filters,packing=packing,packed_context=packed,
        decision='insufficient_evidence',answer=REFUSAL,claims=[],calls=[],answer_version='v6')
    if not packed:report['reason']='empty_packed_context';return report
    try:
        plan=request(provider,prompt('plan'),dict(question=question,untrusted_evidence=[record(r) for r in packed]),
                     Plan,report['calls'],'question_parts')
        if any(not p.strip() or len(encoded(p))-2>240 for p in plan.parts):raise ValueError('Question part exceeds bounded contract')
        report['question_parts']=plan.parts
        catalog=spans(packed);report['span_catalog']=catalog
        if not catalog:report['reason']='model_abstained';return report
        by_id={s['span_id']:s for s in catalog};selected={};report['selections']=[]
        for part in plan.parts:
            choice=request(provider,prompt('select'),selection_payload(question,part,packed,catalog),
                           selection_schema(catalog),report['calls'],'select_part')
            report['selections'].append(dict(part=part,**choice.model_dump()))
            for key in choice.span_ids:selected.setdefault(key,[]).append(part)
        report['selected_span_ids']=list(selected)
        if not selected:report['reason']='model_abstained';return report
        kept=[];report['verification']=[];report['rejected_claims']=[];report['claim_aliases']=[];seen={}
        for key,parts in selected.items():
            item=by_id[key];claim=Claim(chunk_id=item['chunk_id'],supporting_span=item['text'])
            citation=validate_claims(Response(decision='answered',claims=[claim]),packed,filters)[0]
            row=next(r for r in packed if r['chunk_id']==claim.chunk_id)
            identity=(row['document_id'],row['raw_sha256'],row['start']+item['start'],row['start']+item['end'])
            if identity in seen:
                report['claim_aliases'].append(dict(span_id=key,represented_by=seen[identity]));continue
            seen[identity]=key
            verdict=request(provider,prompt('verify'),dict(question=question,requested_parts=parts,scope=filters,
                claim=claim.model_dump(),untrusted_evidence=record(row)),Verification,report['calls'],'verify_one_claim')
            report['verification'].append(dict(span_id=key,**verdict.model_dump()))
            if all((verdict.supported,verdict.relevant,verdict.atomic,verdict.names_preserved)):kept.append((claim,citation))
            else:report['rejected_claims'].append(dict(claim=claim.model_dump(),verdict=verdict.model_dump()))
        if not kept:report['reason']='ValueError: Semantic verifier rejected all claims';return report
        # Source order within each chunk makes separate required facts readable.
        order={r['chunk_id']:i for i,r in enumerate(packed)}
        kept.sort(key=lambda pair:(order[pair[0].chunk_id],next(r for r in packed if r['chunk_id']==pair[0].chunk_id)['text'].find(pair[0].text)))
        report.update(decision='answered',answer='За документом:\n'+'\n'.join(f'«{c.text}» [{c.chunk_id}]' for c,_ in kept),
                      claims=[dict(c.model_dump(),text=c.text,citation=citation) for c,citation in kept])
    except Exception as exc:report.update(reason=f'{type(exc).__name__}: {exc}',execution_error=True)
    return report

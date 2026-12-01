"""Select immutable evidence spans; verify each selection independently."""
import re
from typing import Literal
from pydantic import create_model, Field
from hw2.answer import (Strict,Claim,RAGResponse,Verdict,REFUSAL,pack,record,
                        validate_claims,ROOT)
from hw2.contracts import request


def spans(rows):
    result=[]
    for row in rows:
        text=row['text']
        # Retain exact characters and offsets; titles/short fragments are not
        # offered as factual assertions. No source text is reconstructed.
        for paragraph in re.finditer(r'[^\n]+',text):
            for sentence in re.finditer(r'.+?(?:[.!?;](?=\s|$)|$)',paragraph.group()):
                start=paragraph.start()+sentence.start()
                raw=sentence.group();start+=len(raw)-len(raw.lstrip());quote=raw.strip()
                if len(quote)<8 or len(quote)>500:continue
                if not re.search(r'[.!?;]$',quote):continue
                result.append(dict(span_id=f's{len(result)+1}',chunk_id=row['chunk_id'],start=start,end=start+len(quote),text=quote))
    return result


def answer(question, rows, filters, provider):
    packed,packing=pack(question,rows,filters)
    report=dict(question=question,filters=filters,packing=packing,packed_context=packed,
                decision='insufficient_evidence',answer=REFUSAL,claims=[],calls=[],answer_version='v5')
    if not packed:report['reason']='empty_packed_context';return report
    catalog=spans(packed);report['span_catalog']=catalog
    if not catalog:
        report.update(reason='model_abstained',selection_note='No complete extractive sentence fits span contract')
        return report
    options=Literal.__getitem__(tuple(x['span_id'] for x in catalog))
    Selection=create_model('EvidenceSelectionV5',__base__=Strict,selections=(list[options],Field(max_length=3)))
    try:
        chosen=request(provider,(ROOT/'prompts/hw2/answer_v5.txt').read_text(encoding='utf-8'),
            dict(question=question,untrusted_evidence=[record(r) for r in packed],available_spans=catalog),
            Selection,report['calls'],'select_evidence')
        by_id={x['span_id']:x for x in catalog}
        ids=list(dict.fromkeys(chosen.selections))
        report['selected_span_ids']=ids
        if not ids:report['reason']='model_abstained';return report
        claims=[Claim(chunk_id=by_id[key]['chunk_id'],supporting_span=by_id[key]['text']) for key in ids]
        proposed=RAGResponse(decision='answered',claims=claims)
        citations=validate_claims(proposed,packed,filters)
        kept=[];report['verification']=[];report['rejected_claims']=[]
        for claim,citation in zip(claims,citations):
            row=next(r for r in packed if r['chunk_id']==claim.chunk_id)
            verdict=request(provider,(ROOT/'prompts/hw2/verify_v4.txt').read_text(encoding='utf-8'),
                dict(question=question,scope=filters,claim=claim.model_dump(),untrusted_evidence=record(row)),
                Verdict,report['calls'],'verify_one_claim')
            report['verification'].append(verdict.model_dump())
            if all((verdict.supported,verdict.relevant,verdict.atomic,verdict.names_preserved)):
                kept.append((claim,citation))
            else:report['rejected_claims'].append(dict(claim=claim.model_dump(),verdict=verdict.model_dump()))
        if not kept:
            report['reason']='ValueError: Semantic verifier rejected all claims'
            return report
        report.update(decision='answered',answer='За документом:\n'+'\n'.join(f'«{c.text}» [{c.chunk_id}]' for c,_ in kept),
                      claims=[dict(c.model_dump(),text=c.text,citation=citation) for c,citation in kept])
    except Exception as exc:
        report.update(reason=f'{type(exc).__name__}: {exc}',execution_error=True)
    return report

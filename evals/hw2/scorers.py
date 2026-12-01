"""Deterministic measurements, explicitly not semantic entailment."""
import json
import re
import unicodedata


def norm(text):
    return ' '.join(re.findall(r'[^\W_]+',unicodedata.normalize('NFKC',text).casefold()))


def ratio(n,d): return n/d if d else None


def structure(result):
    errors=[]
    if not result.get('answer','').strip(): errors.append('empty_answer')
    packed=result.get('packed_context',[])
    by_id={c['chunk_id']:c for c in packed}
    if len(by_id)!=len(packed): errors.append('duplicate_packed_id')
    if result.get('packing',{}).get('included_ids')!=[c['chunk_id'] for c in packed]: errors.append('packing_log_mismatch')
    calls=result.get('calls',[])
    if packed:
        try:
            actual=json.loads(calls[0]['user'])['untrusted_evidence']
            expected=[{k:c[k] for k in ('chunk_id','document_id','title','version','text')} for c in packed]
            if actual!=expected: errors.append('not_exact_supplied_context')
        except (KeyError,IndexError,TypeError,ValueError): errors.append('missing_supplied_context_trace')
    claims=result.get('claims',[]);valid=[]
    for i,c in enumerate(claims):
        row=by_id.get(c.get('chunk_id'));issues=[]
        if row is None: issues.append('id_outside_supplied_context')
        else:
            if any(row.get(k)!=v for k,v in result.get('filters',{}).items()): issues.append('cross_scope')
            span=c.get('supporting_span','')
            if not span or span not in row['text']: issues.append('span_absent')
            citation=c.get('citation',{})
            for field in ('chunk_id','document_id','title','locator','sections','pages','version','adventure_group'):
                if citation.get(field)!=row.get(field): issues.append('metadata_mismatch:'+field)
        if not c.get('text','').strip(): issues.append('empty_claim')
        valid.append(not issues);errors.extend(f'claim{i+1}:{x}' for x in issues)
    displayed=set(re.findall(r'\[(chunk_[^\]\s]+)\]',result.get('answer','')))
    if displayed-set(by_id): errors.append('displayed_id_outside_context')
    if displayed-{c.get('chunk_id') for c in claims}: errors.append('untracked_displayed_citation')
    if result.get('decision')=='answered':
        rendered='За документом:\n'+'\n'.join(f"«{c['text']}» [{c['chunk_id']}]" for c in claims)
        if result.get('answer')!=rendered: errors.append('unaccounted_answer_prose')
        if not claims: errors.append('answered_without_claims')
    elif result.get('decision')=='insufficient_evidence':
        if claims: errors.append('abstention_with_claims')
        if result.get('answer')!='Надані документи не встановлюють відповіді на це запитання.': errors.append('unaccounted_refusal_prose')
    else: errors.append('invalid_decision')
    return dict(valid=not errors,errors=errors,valid_citations=sum(valid),total_citations=len(claims),per_claim_valid=valid,
                note='ID, metadata and span checks are structural only, not semantic support.')


def score(result,reference):
    structural=structure(result)
    claims=result.get('claims',[])
    text=' '+norm(' '.join(c['text'] for c in claims))+' '
    facts=reference['essential_facts'];fact_results=[];citation_results=[]
    for fact in facts:
        alternatives=[fact['expected']]+fact.get('accepted_aliases',[])
        matches=[a for a in alternatives if norm(a) and ' '+norm(a)+' ' in text]
        fact_results.append(dict(fact_id=fact['fact_id'],matched=bool(matches),matched_aliases=sorted(set(matches))))
        match=False
        for i,c in enumerate(claims):
            if not structural['per_claim_valid'][i]: continue
            citation=c['citation'];sections={x['section'] for x in citation['sections']};anchors={x.get('anchor') for x in citation['sections']}
            for e in fact['evidence']:
                expected_sections=set(e.get('sections',e.get('section',[])))
                if (citation['document_id']==e['document_id'] and ('version' not in e or citation['version']==e['version']) and (not expected_sections or bool(sections & expected_sections))
                    and (not e.get('pages') or bool(set(citation['pages']) & set(e['pages'])))
                    and (not e.get('anchors') or bool(anchors & set(e['anchors'])))):
                    match=True
        citation_results.append(dict(fact_id=fact['fact_id'],expected_locator_found=match))
    answerable=reference['expected_answerability']=='answerable'
    substantive=result.get('decision')=='answered' and bool(claims)
    abstained=result.get('decision')=='insufficient_evidence' and not claims and structural['valid']
    execution_error=bool(result.get('execution_error'))
    # Answerer validation/transport errors must not earn abstention credit.
    reason=result.get('reason','')
    legitimate=('','model_abstained','empty_packed_context','no_assertive_claims','ValueError: Semantic verifier rejected all claims','ValueError: Semantic verifier rejected claim(s)')
    if not substantive and reason not in legitimate: execution_error=True
    return dict(structural=structural,execution_error=execution_error,
        expected_answerable=answerable,substantive_answer=substantive,
        answerable_covered=answerable and substantive and not execution_error,
        wrong_abstention=answerable and abstained and not execution_error,
        correct_abstention=not answerable and abstained and not execution_error,
        incorrect_answer_on_unanswerable=not answerable and substantive,
        facts=dict(found=sum(x['matched'] for x in fact_results),required=len(facts),score=ratio(sum(x['matched'] for x in fact_results),len(facts)),items=fact_results,semantics='normalized exact phrase/alias match only; negation or wrong relations can still match'),
        citations=dict(found=sum(x['expected_locator_found'] for x in citation_results),required=len(facts),score=ratio(sum(x['expected_locator_found'] for x in citation_results),len(facts)),items=citation_results,semantics='document/section/page-or-anchor coverage, not entailment'))


def aggregate(items):
    deterministic=[x['deterministic'] for x in items]
    answerable=sum(x['expected_answerable'] for x in deterministic)
    unanswerable=len(items)-answerable
    judged=[x['judge'] for x in items if x['judge']['status']=='ok']
    supported=sum(x['faithfulness']['supported'] for x in judged)
    assessed=sum(x['faithfulness']['assessed'] for x in judged)
    return dict(questions=len(items),answerable=answerable,unanswerable=unanswerable,
        answerable_coverage=dict(covered=sum(x['answerable_covered'] for x in deterministic),total=answerable,rate=ratio(sum(x['answerable_covered'] for x in deterministic),answerable)),
        wrong_abstentions=sum(x['wrong_abstention'] for x in deterministic),correct_abstentions=sum(x['correct_abstention'] for x in deterministic),
        answer_execution_errors=sum(x['execution_error'] for x in deterministic),
        judge_eval_errors=sum(x['judge']['status']=='eval_error' for x in items),
        faithfulness=dict(supported=supported,assessed=assessed,rate=ratio(supported,assessed),not_assessed_questions=sum(x['judge']['status']!='ok' or x['judge']['faithfulness']['assessed']==0 for x in items)),
        note='Faithfulness is supported/assessed among successful assessments; zero assessed => null, never 1. Coverage, refusals and errors are separate.')

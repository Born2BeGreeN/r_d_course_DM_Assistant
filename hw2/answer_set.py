"""Validate pending held-out labels; freeze only after actual review and corpus readiness."""
import argparse
from collections import Counter
from datetime import date
import hashlib
import json
from pathlib import Path
import re
import unicodedata
from bs4 import BeautifulSoup
from hw2.answer_runtime import RuntimeQuestion
from hw2.retrieval import ROOT, DATA, digest, encoded, fingerprint

DIRECTORY=ROOT/'evals/hw2/answers'
def read(path): return json.loads(path.read_text(encoding='utf-8-sig'))
def lines(path): return [json.loads(x) for x in path.read_text(encoding='utf-8-sig').splitlines() if x.strip()]
def normalized(q): return re.sub(r'[^\w]+',' ',unicodedata.normalize('NFKC',q).casefold()).strip()
def label_hash(row): return hashlib.sha256(encoded({k:v for k,v in row.items() if k!='review'})).hexdigest()
def require(ok,message):
    if not ok: raise ValueError(message)


def validate(rows=None):
    rows=lines(DIRECTORY/'candidates.jsonl') if rows is None else rows
    lock=read(DIRECTORY/'source_lock.json')
    for path,value in lock['files'].items(): require(digest(ROOT/path)==value,f'Source snapshot changed: {path}')
    docs={(x['document_id'],x['version']):x for x in lines(DATA/'manifest.jsonl')}
    chunks={x['chunk_id']:x for x in lines(DATA/'chunks.jsonl')}
    sources={(x['document_id'],x.get('version')):x for x in lines(DATA/'sources.jsonl')}
    staged=read(DIRECTORY/'staged_sources.json')
    stage_by_id={s['chunk_id']:s for s in staged}
    for s in staged:
        path=ROOT/s['locator'];require(digest(path)==s['raw_sha256'],'Staged source changed')
        if s['publication_status']=='approved':
            review=s.get('human_review',{})
            require(review.get('status')=='approved' and bool(review.get('reviewer'))
                    and review.get('raw_sha256')==s['raw_sha256'] and review.get('version')==s['version'],
                    'Stale or missing staged source approval')
            date.fromisoformat(review['reviewed_on'])
        soup=BeautifulSoup(path.read_bytes(),'html.parser')
        require(soup.find(id=s['anchor']).find_next('p').get_text()==s['text'],'Staged span extraction differs')
        for field in ('version','status'):
            require(soup.find('meta',attrs={'name':field})['content']==s['version' if field=='version' else 'revision_status'],'Version metadata mismatch')
        relation='supersedes' if s['version']=='2.0' else 'superseded-by'
        require(soup.find('meta',attrs={'name':relation})['content']==('1.0' if s['version']=='2.0' else '2.0'),'Missing explicit supersession')
    dev=lines(ROOT/'evals/hw2/retrieval/questions.jsonl')
    excluded=[dict(origin='retrieval_development',question=x['question']) for x in dev]
    calibration=ROOT/'evals/hw2/judge_calibration'
    registry=read(calibration/'registry.json')
    excluded.extend(dict(origin='judge_calibration',question=x['question']) for x in registry['inputs'])
    for p in calibration.rglob('*.jsonl'):
        excluded.extend(dict(origin=str(p.relative_to(ROOT)),question=x.get('question',x.get('runtime',{}).get('question',''))) for x in lines(p))
    # Prior answer-prompt smoke questions are also excluded even though not judge calibration.
    excluded.extend(read(DIRECTORY/'development_exclusions.json'))
    forbidden={normalized(x['question']) for x in excluded}
    dev_spans={e['quote'] for x in dev for e in x['required_evidence']}
    require(len(rows)==20,'Require 20 candidates')
    require(Counter(x['category'] for x in rows)=={'ordinary':12,'trap':4,'no_answer':4},'Category balance changed')
    require(len({x['question_id'] for x in rows})==20,'Duplicate IDs')
    seen=set();pending=[];blockers=[]
    staged_ids=[]
    for row in rows:
        key=row['question_id'];runtime=RuntimeQuestion.from_dict(row['runtime']);q=normalized(runtime.question)
        require(q not in seen and q not in forbidden,f'Duplicate or leaked question: {key}');seen.add(q)
        require(row['split']=='held_out_answer_test',f'Wrong split: {key}')
        origin=row['scope_origin']
        if runtime.scope:
            require(isinstance(origin['user_phrase'],str) and origin['user_phrase'] in runtime.question,f'Scope not user-supplied: {key}')
            if 'version' in runtime.scope: require(runtime.scope['version'] in runtime.question,f'Version not user supplied: {key}')
        else: require(origin['kind']=='catalog_wide',f'Unjustified scope: {key}')
        answerable=row['expected_answerability']=='answerable'
        if row.get('trap_type')=='obsolete_current_version' and row.get('readiness')=='pending_human_review':
            for edition in row['version_evidence']:
                source=sources[(edition['document_id'],edition['version'])]
                require(all(edition[k]==source.get(k) for k in edition),'Promoted version metadata differs')
                require(source['publication_status']=='approved' and source['human_review']['raw_sha256']==source['raw_sha256'],
                        'Promoted version approval missing or stale')
        require(row['expected_answerability'] in ('answerable','unanswerable'),f'Invalid answerability: {key}')
        if row['category']=='ordinary': require(answerable,f'Ordinary must be answerable: {key}')
        if row['category']=='no_answer': require(not answerable,f'No-answer must abstain: {key}')
        require(bool(row['essential_facts'])==answerable,f'Fact balance: {key}')
        require(row['expected_evidence']==[e for f in row['essential_facts'] for e in f['evidence']],f'Evidence flatten mismatch: {key}')
        for fact in row['essential_facts']:
            require(bool(fact['expected']) and bool(fact['accepted_aliases']),f'Fact/aliases missing: {key}')
            for e in fact['evidence']:
                quote=e['supporting_span']; require(quote not in dev_spans,f'Development evidence reused: {key}')
                if e['resolution']=='staged_source_not_in_runtime_index':
                    staged_ids.append(key)
                    s=stage_by_id[e['alternative_chunk_ids'][0]]
                    require(s['document_id']==e['document_id'] and s['version']==e['version'] and quote in s['text'],'Staged evidence mismatch')
                    require(s['raw_sha256']==e['raw_sha256'] and s['locator']==e['locator'],'Staged provenance mismatch')
                    source_pending=any(x['publication_status']!='approved' for x in staged)
                    blockers.append(f'{key}: '+('source approval, ' if source_pending else '')+'corpus ingestion, index/strategy refresh and final question review required')
                    continue
                d=docs[(e['document_id'],e['version'])];s=sources[(e['document_id'],e['version'])]
                require(d['public_index_eligible'] and s['publication_status']=='approved',f'Unapproved source: {key}')
                require(digest(ROOT/s['locator'])==s['raw_sha256']==e['raw_sha256']==d['raw_sha256'],f'Raw hash mismatch: {key}')
                require(e['normalized_sha256']==d['normalized_sha256'] and hashlib.sha256(d['normalized_text'].encode()).hexdigest()==d['normalized_sha256'],f'Normalized hash mismatch: {key}')
                require(d['normalized_text'][e['start']:e['end']]==quote,f'Span mismatch: {key}')
                require(e['locator']==d['locator'] and e['title']==d['title'] and e['version']==d['version'] and e['provenance']==s['provenance'],f'Provenance metadata mismatch: {key}')
                blocks=[b for b in d['blocks'] if b['start']<e['end'] and b['end']>e['start']]
                require(e['pages']==sorted({b['page'] for b in blocks if b.get('page')}) and e['anchors']==sorted({b['anchor'] for b in blocks if b.get('anchor')}) and e['section']==sorted({b['section'] for b in blocks}),f'Source locator mismatch: {key}')
                require(bool(e['alternative_chunk_ids']),f'No resolved chunks: {key}')
                for cid in e['alternative_chunk_ids']:
                    c=chunks[cid]
                    require(c['document_id']==e['document_id'] and c['start']<=e['start'] and c['end']>=e['end'] and quote in c['text'],f'Chunk mismatch: {key}')
                    require(all(c.get(k)==v for k,v in runtime.scope.items()),f'Evidence outside user scope: {key}')
        if not answerable:
            a=row['absence_search'];require(a and not row['expected_evidence'],f'No-answer audit required: {key}')
            matched=[d for d in docs.values() if all(d.get(k)==v for k,v in runtime.scope.items())]
            require(sorted(a['document_ids'])==sorted(d['document_id'] for d in matched),f'Absence scope coverage: {key}')
            require(a['characters_inspected']==sum(len(d['normalized_text']) for d in matched),'Absence coverage length mismatch')
            for d in matched:
                require(a['normalized_sha256'][d['document_id']]==d['normalized_sha256'],'Stale absence audit')
                require(a['raw_sha256'][d['document_id']]==d['raw_sha256'] and digest(ROOT/d['locator'])==d['raw_sha256'],'Absence raw source mismatch')
                for search in a['searches']:
                    text=d['normalized_text'];term=search['term']
                    actual=[i for i in range(len(text)) if text[i:i+len(term)].casefold()==term.casefold()]
                    require(actual==[m['start'] for m in search['matches']],f'Absence search changed: {key}')
        review=row['review']
        require(review['status'] in ('pending','approved','rejected'),f'Unknown review status: {key}')
        if review['status']!='approved': pending.append(key)
        else:
            require(bool(review['reviewer']) and review['record_sha256']==label_hash(row),f'Stale/unnamed approval: {key}')
            date.fromisoformat(review['reviewed_on'])
    require(Counter(r['expected_answerability'] for r in rows)=={'answerable':15,'unanswerable':5},'Expected independent answerability balance changed')
    return dict(status='pending' if pending or blockers else 'ready',questions=20,categories=dict(Counter(r['category'] for r in rows)),
        answerability=dict(Counter(r['expected_answerability'] for r in rows)),pending_review_ids=pending,blockers=sorted(set(blockers)),
        duplicate_questions=0,resolved_frozen_questions=len(rows)-len(set(staged_ids)),staged_questions=sorted(set(staged_ids)),
        calibration_status=registry['status'],semantic_duplicate_review='pending human review; exact normalized questions and identical development spans checked',
        proposed_record_hashes={r['question_id']:label_hash(r) for r in rows})


def worksheet(rows,report):
    parts=['# Held-out answers: ручний перегляд\n',f"Потребують перегляду: {', '.join(report['pending_review_ids']) or 'немає'}. Це еталони для перевірки, не підказки генератору.\n"]
    for r in rows:
        parts += [f"## {r['question_id']} · {r['category']} · {r['expected_answerability']}\n",r['runtime']['question']+'\n',
            'User scope: `'+json.dumps(r['runtime']['scope'],ensure_ascii=False)+'`\n',
            '**Очікується:** '+r['expected_answer']+'\n','**Пояснення:** '+r['rationale']+'\n']
        for f in r['essential_facts']:
            parts += [f"- {f['fact_id']}: {f['expected']}; aliases: {', '.join(f['accepted_aliases'])}\n"]
            for e in f['evidence']:
                parts += [f"  - {e['document_id']} v{e['version']} · {e['section']} · PDF {e['pages']} / HTML {e['anchors']} · `{e['locator']}`\n",
                    f"  - > {e['supporting_span']}\n",f"  - Alternative chunks (один факт): {', '.join(e['alternative_chunk_ids'])}; {e['resolution']}\n"]
        if r['absence_search']:
            a=r['absence_search'];parts += ['**Пошук відсутності:** '+a['conclusion']+'\n',f"Повний текст: {a['characters_inspected']} символів. Терміни та збіги: "+', '.join(f"{s['term']}={len(s['matches'])}" for s in a['searches'])+'. Повні контексти збігів є в JSON. Перевірте оригінальний PDF; нуль збігів сам по собі не доводить відсутність.\n']
        review=r['review']
        parts += [f"Review: **{review['status']}**; reviewer: {review.get('reviewer') or '—'}; дата: {review.get('reviewed_on') or '—'}.\n",f"Поточний record_sha256: `{report['proposed_record_hashes'][r['question_id']]}`\n"]
    (DIRECTORY/'WORKSHEET.md').write_text('\n'.join(parts),encoding='utf-8')


def freeze(rows,report):
    report=validate(rows)
    require(not report['pending_review_ids'] and not report['blockers'],'Freeze blocked: missing genuine reviews or corpus promotion; see validation.json')
    from hw2.answer import MODEL, MODEL_DIGEST, STRATEGY, WINDOW, OUTPUT, EVIDENCE_CAP
    from hw2.reranker import MODEL as RERANKER
    strategy=read(STRATEGY);index,evidence=fingerprint()
    require(strategy['chunks_sha256']==digest(DATA/'chunks.jsonl') and strategy['manifest_sha256']==digest(DATA/'manifest.jsonl'),'Selected strategy corpus differs')
    require((DATA/'indexes'/index/'ready.json').exists(),'Runtime index is not built')
    frozen=dict(dataset_sha256=digest(DIRECTORY/'candidates.jsonl'),index_id=index,index_fingerprint=evidence,
        strategy=strategy,strategy_file_sha256=digest(STRATEGY),answer_model=MODEL,answer_model_digest=MODEL_DIGEST,reranker=RERANKER,
        prompt_hashes={p:digest(ROOT/p) for p in ('prompts/hw2/answer_v4.txt','prompts/hw2/verify_v3.txt')},
        code_hashes={p:digest(ROOT/p) for p in ('hw2/answer.py','hw2/answer_runtime.py','hw2/answer_set.py')},
        budgets=dict(window=WINDOW,output=OUTPUT,evidence_cap=EVIDENCE_CAP),
        calibration_files={p.relative_to(ROOT).as_posix():digest(p) for p in (ROOT/'evals/hw2/judge_calibration').rglob('*') if p.is_file()})
    frozen['development_exclusions_sha256']=digest(DIRECTORY/'development_exclusions.json')
    require(not (DIRECTORY/'freeze.json').exists() and not (DIRECTORY/'runtime.jsonl').exists(),'Refuse to overwrite freeze/runtime export')
    with (DIRECTORY/'freeze.json').open('x',encoding='utf-8') as f: json.dump(frozen,f,ensure_ascii=False,indent=2)
    with (DIRECTORY/'runtime.jsonl').open('x',encoding='utf-8') as f:
        for r in rows:
            RuntimeQuestion.from_dict(r['runtime'])
            f.write(json.dumps(dict(question_id=r['question_id'],runtime=r['runtime']),ensure_ascii=False)+'\n')


def main():
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('--freeze',action='store_true');args=parser.parse_args()
    rows=lines(DIRECTORY/'candidates.jsonl');report=validate(rows)
    (DIRECTORY/'validation.json').write_text(json.dumps(report,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    worksheet(rows,report)
    print(json.dumps(report,ensure_ascii=False,indent=2))
    if args.freeze: freeze(rows,report)

if __name__=='__main__': main()

"""Collect real local development answers; never tune on the held-out set."""
import argparse
from datetime import datetime, timezone
import hashlib
import json
from pathlib import Path
import uuid
from hw2.answer_runtime import RuntimeQuestion, invoke
from hw2.retrieval import ROOT, encoded, digest

CAL=ROOT/'evals/hw2/judge_calibration'
def read(p): return json.loads(p.read_text(encoding='utf-8-sig'))
def lines(p): return [json.loads(x) for x in p.read_text(encoding='utf-8-sig').splitlines() if x.strip()]
def write(p,x): p.write_bytes(encoded(x)+b'\n')
def key(text): return ' '.join(text.casefold().split())

def prepare():
    dev=lines(ROOT/'evals/hw2/retrieval/questions.jsonl')
    reviews={r['question_id']:r for r in read(ROOT/'evals/hw2/retrieval/reviews.json')}
    held={key(r['runtime']['question']) for r in lines(ROOT/'evals/hw2/answers/candidates.jsonl')}
    cases=[]
    for q in dev:
        review=reviews[q['question_id']]
        assert review['status']=='approved' and review['label_sha256']==hashlib.sha256(encoded(q)).hexdigest()
        facts=[dict(fact_id=f'fact{i}',expected=e['quote'],accepted_aliases=[e['quote']],evidence=[dict(document_id=e['document_id'],sections=e['sections'],pages=e['pages'],anchors=e['anchors'],supporting_span=e['quote'],alternative_chunk_ids=e['alternative_chunk_ids'])]) for i,e in enumerate(q['required_evidence'],1)]
        cases.append(dict(case_id='cal_'+q['question_id'],question=q['question'],scope=q['filters'],expected_answerability='answerable',essential_facts=facts,reference_origin='reviewed_retrieval_development',reference_review=review,kind='ordinary',reference_status='reviewed evidence; exact-quote lexical aliases only'))
    for name,question,scope,why,kind in [
        ('missing','Яка точна дата народження Nell Vey?',{'document_id':'dm_redwater_nell_vey'},'Full 2082-character Nell note gives no birth date. Search born/birth/date; human reference review remains pending.','no_answer'),
        ('wrong_scope','Що означає квадратна позначка в журналі Nell Vey?',{'document_id':'dm_witchlight_borrowed_echo_booth'},'Full Borrowed Echo Booth note does not mention Nell Vey or her ledger. Explicitly wrong adventure scope; do not use the Nell note. Human reference review remains pending.','trap')]:
        cases.append(dict(case_id='cal_'+name,question=question,scope=scope,expected_answerability='unanswerable',essential_facts=[],reference_origin='prior_answer_development_smoke',kind=kind,absence_rationale=why,reference_status='pending human reference review'))
    assert len({key(c['question'])+str(c['scope']) for c in cases})==len(cases)
    assert all(key(c['question']) not in held for c in cases)
    return cases


def collect():
    if (CAL/'human_reviews.json').exists():
        raise FileExistsError('Existing human calibration round must be preserved; use a separate round directory')
    cases=prepare()
    run_id=datetime.now(timezone.utc).strftime('%Y%m%dT%H%M%SZ_')+uuid.uuid4().hex[:8]
    directory=ROOT/'results/hw2/calibration'/run_id
    directory.mkdir(parents=True)
    write(directory/'references.json',cases)
    write(CAL/'registry.json',dict(status='collecting_real_answers_human_review_pending',inputs=[dict(question=c['question'],scope=c['scope'],case_id=c['case_id']) for c in cases],policy='Development only; held-out labels are never generator inputs.',active_run=directory.relative_to(ROOT).as_posix()))
    manifest=[]
    for case in cases:
        request=RuntimeQuestion.from_dict(dict(question=case['question'],scope=case['scope']))
        try:
            response,path=invoke(request)
            record=dict(case_id=case['case_id'],answer_log=path.relative_to(ROOT).as_posix(),answer_log_sha256=digest(path))
        except Exception as exc:
            record=dict(case_id=case['case_id'],eval_error=f'{type(exc).__name__}: {exc}')
        manifest.append(record);write(directory/'manifest.json',manifest)
        print(f"Collected {len(manifest)}/{len(cases)}; machine judgments withheld",flush=True)
    worksheet(directory)
    write(CAL/'registry.json',dict(status='answers_collected_human_verdicts_pending',inputs=[dict(question=c['question'],scope=c['scope'],case_id=c['case_id']) for c in cases],active_run=directory.relative_to(ROOT).as_posix(),policy='No machine scores until human reviews are complete. Do not use held-out inputs.'))
    count=sum('answer_log' in r and read(ROOT/r['answer_log']).get('calls')!=[] for r in manifest)
    if count<10: raise RuntimeError(f'Only {count} actual local answer attempts; at least 10 required')
    print(f'Real local answer attempts: {count}. Human worksheet: {CAL / "WORKSHEET.md"}',flush=True)


def worksheet(directory):
    cases={c['case_id']:c for c in read(directory/'references.json')}
    labels=[];parts=['# Калібрування судді: людський перегляд\n',
        'Машинні оцінки приховано: окремий evaluator ще не запускався. Не відкривайте внутрішні answer logs до завершення розмітки: там є рішення внутрішнього перевіряльника answerer.\n',
        '**PASS**: відповідь відповідає на всі суттєві частини запитання, не містить хибних/непідтверджених фактів; кожне твердження підтримане його цитованим фактично переданим контекстом і правильним scope. Для відмови PASS лише якщо відповідь справді відсутня в заявленому корпусному scope. **FAIL**: будь-яка фактична помилка, істотна неповнота, неправильна цитата/scope, вигаданий факт або відмова на запитання з відповіддю. Саме входження цитати у текст ще не доводить підтримки.\n',
        'Введіть pass або fail у поле overall файлу human_reviews.json для відповідного case_id; reviewer, reviewed_on (YYYY-MM-DD), notes. Відмова через втрату доказу під час retrieval не робить відповідне запитання безвідповідним. Еталони нижче потрібні людині, генератор їх не отримував.\n']
    for entry in read(directory/'manifest.json'):
        cid=entry['case_id'];c=cases[cid]
        parts += [f'## {cid}\n',c['question']+'\n','Scope: `'+json.dumps(c['scope'],ensure_ascii=False)+'`\n']
        if 'answer_log' not in entry:
            parts+=['Збір відповіді не завершився. Це помилка виконання, а не відповідь.\n'];continue
        r=read(ROOT/entry['answer_log'])
        blind=dict(case_id=cid,question=r['question'],scope=r['filters'],answer=r['answer'],claims=r['claims'],packed_context=r['packed_context'],prompt_version=r['prompt_version'],model=r['ollama_runtime']['model'],runtime_index_id=r['runtime_index_id'],strategy_id=r['strategy']['strategy_id'],answer_code_sha256=r['answer_code_sha256'],prompt_hashes=[x.get('system_sha256') for x in r['calls']])
        write(directory/(cid+'_blind.json'),blind)
        labels.append(dict(case_id=cid,answer_log_sha256=entry['answer_log_sha256'],blind_sha256=digest(directory/(cid+'_blind.json')),overall=None,reviewer=None,reviewed_on=None,notes=''))
        parts += ['**Відповідь:**\n\n'+r['answer']+'\n','**Еталон для перевірки повноти:**\n']
        if not c['essential_facts']: parts+=[c['absence_rationale']+'\n']
        for f in c['essential_facts']:
            parts += ['- '+f['expected']+'\n']
            for e in f['evidence']: parts += [f"  - {e['document_id']} | {e['sections']} | PDF {e['pages']} / HTML {e['anchors']}\n"]
        parts+=['**Цитати відповіді:**\n']
        for claim in r['claims']:
            parts += [f"- `{claim['chunk_id']}` — {claim['supporting_span']}\n",json.dumps(claim.get('citation'),ensure_ascii=False)+'\n']
        parts+=['**Увесь фактично переданий контекст:**\n']
        for chunk in r['packed_context']:
            parts += [f"### `{chunk['chunk_id']}` · {chunk['title']}\n",f"Документ {chunk['document_id']}, версія {chunk['version']}, PDF {chunk['pages']}, розділи {chunk['sections']}, locator `{chunk['locator']}`\n",chunk['text']+'\n']
        parts+=['Ваша оцінка: залишена порожньою. Заповніть відповідний запис у human_reviews.json.\n']
    target=CAL/'human_reviews.json'
    if target.exists(): raise FileExistsError('Preserve existing human reviews; create a new calibration round')
    target.write_text(json.dumps(labels,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    (CAL/'WORKSHEET.md').write_text('\n'.join(parts),encoding='utf-8')

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__);parser.add_argument('command',choices=['collect']);parser.parse_args();collect()

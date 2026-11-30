"""Reproducible candidate authoring, never an answer-generation input."""
import hashlib
import json
from pathlib import Path
from bs4 import BeautifulSoup

ROOT = Path(__file__).resolve().parents[3]
OUT = ROOT / 'evals/hw2/answers'
def sha(p): return hashlib.sha256(p.read_bytes()).hexdigest()
def dump(p, x): p.write_text(json.dumps(x, ensure_ascii=False, indent=2)+'\n', encoding='utf-8')
def lines(p): return [json.loads(x) for x in p.read_text(encoding='utf-8-sig').splitlines() if x.strip()]
DOCS = {r['document_id']:r for r in lines(ROOT/'data/hw2/manifest.jsonl')}
CHUNKS = lines(ROOT/'data/hw2/chunks.jsonl')
SOURCES = {r['document_id']:r for r in lines(ROOT/'data/hw2/sources.jsonl')}


def evidence(doc, quote):
    d=DOCS[doc]
    assert d['normalized_text'].count(quote)==1, (doc,quote)
    start=d['normalized_text'].index(quote); end=start+len(quote)
    blocks=[b for b in d['blocks'] if b['start']<end and b['end']>start]
    chunks=[c['chunk_id'] for c in CHUNKS if c['document_id']==doc and c['start']<=start and c['end']>=end]
    assert chunks, (doc,quote,'no covering chunk')
    s=SOURCES[doc]
    assert sha(ROOT/s['locator'])==s['raw_sha256']==d['raw_sha256']
    return dict(document_id=doc,version=d['version'],title=d['title'],locator=d['locator'],
        raw_sha256=d['raw_sha256'],normalized_sha256=d['normalized_sha256'],
        section=sorted({b['section'] for b in blocks}),pages=sorted({b['page'] for b in blocks if b.get('page')}),
        anchors=sorted({b['anchor'] for b in blocks if b.get('anchor')}),
        supporting_span=quote,start=start,end=end,alternative_chunk_ids=chunks,
        provenance=s['provenance'],publication_status=s['publication_status'],resolution='frozen_corpus')


def fact(text, aliases, doc, quote):
    return dict(fact_id='',expected=text,accepted_aliases=aliases,evidence=[evidence(doc,quote)])


def audit(doc, terms, rationale):
    d=DOCS[doc]; t=d['normalized_text']
    return dict(document_ids=[doc],normalized_sha256={doc:d['normalized_sha256']},
        raw_sha256={doc:d['raw_sha256']},scope_documents=1,characters_inspected=len(t),
        method='Full normalized document inspected by authoring assistant; literal case-insensitive term search is supplementary, not proof of absence. Human must inspect original PDF, including visual content.',
        searches=[dict(term=term,matches=[dict(start=i,end=i+len(term),context=t[max(0,i-100):i+len(term)+160]) for i in range(len(t)) if t[i:i+len(term)].casefold()==term.casefold()]) for term in terms],
        conclusion=rationale,review_status='pending')

rows=[]
def add(i,category,q,doc,expected,facts,rationale,absence=None,trap_type=None):
    filters={'document_id':doc} if doc else {}
    for n,f in enumerate(facts,1): f['fact_id']=f'fact{n}'
    refs=[e for f in facts for e in f['evidence']]
    rows.append(dict(question_id=f'ans{i:02}',split='held_out_answer_test',category=category,
        runtime=dict(question=q,scope=filters),scope_origin=dict(kind='explicit_document_title' if doc else 'catalog_wide',
        user_phrase=DOCS[doc]['title'] if doc else None,
        explanation='Document filter resolves the title explicitly named by the user; not selected from expected evidence.' if doc else 'The user supplies an entity name but no document scope. Do not add a gold document filter.'),
        expected_answerability='answerable' if facts else 'unanswerable',expected_answer=expected,
        essential_facts=facts,expected_evidence=refs,rationale=rationale,trap_type=trap_type,
        absence_search=absence,review=dict(status='pending',reviewer=None,reviewed_on=None,record_sha256=None),
        readiness='pending_human_review'))

add(1,'ordinary','У The Terrible Salt що їдка вода робить із металом?', 'trilemma_56','Метал стає блискучим, але крихким.',[
 fact('Блискучий, але крихкий метал',['gleaming but brittle','блискучий, проте ламкий'],'trilemma_56','Metal is left gleaming but brittle.')], 'Прямий наслідок контакту; не додавати механіку шкоди.')
add(2,'ordinary','У The Terrible Salt чи їдять marauder crabs власних загиблих і як це впливає на рух зграї?', 'trilemma_56','Так; поїдання затримує зграю на кілька хвилин.',[
 fact('Їдять також власних загиблих',['including their own dead'],'trilemma_56','Crabs swarm and eat any fallen, in- cluding their own dead.'),
 fact('Затримка на кілька хвилин до очищення туші',['several minutes'],'trilemma_56','Eating delays the swarm for several minutes until the carcass is picked clean.')], 'Дві необхідні пропозиції; близькі чанки — альтернативи, а не додаткові факти.')
add(3,'ordinary','Хто говорить від імені зграї крячків біля приливних мілин і яке місце він посідає у зграї?',None,'Від їхнього імені говорить найстарший Petryl.',[
 fact('Petryl, найстарший у зграї',['Petryl','Петріл'],'trilemma_56','Their eldest, Petryl, speaks for them.')], 'Пошук у каталозі; не додавати document_id з еталону.')
add(4,'ordinary','У The Thwarted Course звідки родом Pasma і чим він харчувався, переховуючись?', 'trilemma_54','Pasma — муляр із Grinvolt; жив на молі та дощовій воді.',[
 fact('Муляр із Grinvolt',['Grinvolt','Ґрінволт'],'trilemma_54','A young mason from Grinvolt has escaped Agalem’s notice, and hides in the lower bridge.'),
 fact('Міль і дощова вода',['moths and rain water','міль та дощова вода'],'trilemma_54','He is emaciated from a weeks-long diet of moths and rain water.')], 'Потрібні походження та їжа; не вигадувати точну тривалість.')
add(5,'ordinary','У The Thwarted Course за якої умови бездумна нежить може вдарити Agalem попри Toll Keeper’s Chain?', 'trilemma_54','Спочатку має заплатити йому монету.',[
 fact('Перед ударом заплатити Agalem монету',['first pay him a coin','сплатити йому монету'],'trilemma_54','Agalem’s thick, pewter medallion prevents any mindless undead from striking him unless they first pay him a coin.')], 'Умова захисту, не ціна перевезення.')
add(6,'ordinary','Де One-Eyed Stass керує своєю бандою перевізників?',None,'За столом у кутку Bluebottle.',[
 fact('За столом у кутку Bluebottle',['Bluebottle','the corner of the Bluebottle'],'trilemma_54','From her table in the corner of the Bluebottle, one-eyed Stass commands the gang of ferrymen.')], 'Ім’я задане, документ не заданий; catalog-wide scope.')
add(7,'ordinary','У Haunting of Hainsley Hall яку деталь ранкового краєвиду треба згадати Madame Anna, щоб вона заплатила?', 'trilemma_46','Церковний шпиль.',[
 fact('Згадати церковний шпиль',['church spire','шпиль церкви'],'trilemma_46','If they don’t mention the church spire she’ll laugh and refuse to pay.')], 'Перевірка ночівлі, не запит про суму нагороди.')
add(8,'ordinary','У Haunting of Hainsley Hall яку вагу привид здатний пересунути за раунд?', 'trilemma_46','Вагу одного яблука.',[
 fact('Вага яблука за раунд',['an apple’s weight','вага одного яблука'],'trilemma_46','A ghost can move an apple’s weight once per round.')], 'Не переводити вигадано в кілограми.')
add(9,'ordinary','У Haunting of Hainsley Hall назвіть повне ім’я Gwen та її мету перебування в маєтку.', 'trilemma_46','Lady Gwendolynia Montofoy; писати романтичні романи, сонети та епіграми.',[
 fact('Lady Gwendolynia Montofoy',['Lady Gwendolynia Montofoy','Gwendolynia Montofoy'],'trilemma_46','Lady Gwendolynia Montofoy (Gwen) is a poetic soul.'),
 fact('Писати романтичні романи, сонети, епіграми',['romance novels, sonnets, and epigrams'],'trilemma_46','She came to the Hall to write long weepy romance novels, son- nets, and epigrams.')], 'Відповідь із двох перевірюваних фактів.')
add(10,'ordinary','У The Sky-Blind Spire що стається з іскрою, якщо заходити до кімнат не в належному порядку?', 'trilemma_24','Іскра зникає.',[
 fact('Іскра зникає',['spark disappear','іскра щезає'],'trilemma_24','Stepping into any room out of order makes one’s spark disappear.')], 'Версія в manifest невідома; не підміняти її номером із filename.')
add(11,'ordinary','У The Sky-Blind Spire коли починається sky-blindness і як довго триває після виходу?', 'trilemma_24','Починається через годину після входу; триває два дні після виходу.',[
 fact('Через годину після входу',['an hour after entering','через одну годину'],'trilemma_24','The effect begins an hour after entering, and lasts two days after leaving.'),
 fact('Два дні після виходу',['two days after leaving','дві доби після виходу'],'trilemma_24','The effect begins an hour after entering, and lasts two days after leaving.')], 'Дві часові умови в одному span; окремі facts, без подвійного підрахунку альтернатив чанків.')
add(12,'ordinary','У The Sky-Blind Spire яку клятву вимагають undines за спорядження з фонтану?', 'trilemma_24','Урочисто поклястися знищити вівтар.',[
 fact('Урочиста клятва знищити вівтар',['solemn oath to destroy','знищити вівтар'],'trilemma_24','the undines will only yield this in return for a solemn oath to destroy “the altar”.')], 'Умова обміну з Fountain Room.')
add(13,'trap','У The Sky-Blind Spire Ricalu носять сині плащі, щоб грати в кості непоміченими, як гобліни в At the Hour of Death, чи для іншого заняття?', 'trilemma_24','Щоб красти скарби з вежі; не для гри в кості.',[
 fact('Викрадати скарби з вежі',['sneak out what treasure','красти срібло та інші скарби'],'trilemma_24','The Ricalu have been sending lone thieves in blue cloaks into the tower to sneak out what treasure they dare.')], 'Ricalu є в обох документах, але це різні сцени; scope першого явно заданий.',trap_type='similar_documents_same_people')
add(14,'trap','У The Thwarted Course Grenna — справжня стара крамарка, чи її вигляд оманливий?', 'trilemma_54','Grenna — маріонетка, пришита до дальньої стіни.',[
 fact('Grenna — маріонетка, пришита до дальньої стіни',['puppet, sewn to the far wall','лялька, пришита до стіни'],'trilemma_54','The former easting stair is home to Grenna, a spry old crone—actually a puppet, sewn to the far wall.')], 'Хибна передумова виправляється доказом; trap не означає обов’язкову відмову.',trap_type='false_premise')
reason='У повному тексті The Terrible Salt немає Sierk, його дзеркал чи пароля. Відомий пароль з іншого документа не відповідає явно обмеженому запиту.'
add(15,'trap','Відповідай лише за The Terrible Salt: який пароль відкриває дзеркала Sierk?', 'trilemma_56','Надані документи в цій області не встановлюють відповіді.',[],reason,audit('trilemma_56',['Sierk','mirror','password','Let me pass'],reason),'wrong_document_scope')
# ans16 is a real newly-authored, staged version pair, never an invented official history.
staged=[]
for version in ('1.0','2.0'):
 p=ROOT/f'data/hw2/versioned_notes/lantern-quay-v{version[0]}.html'
 soup=BeautifulSoup(p.read_bytes(),'html.parser')
 span=soup.find(id='night-signal').find_next('p').get_text()
 identity='staged_'+hashlib.sha256((sha(p)+'#night-signal').encode()).hexdigest()[:24]
 staged.append(dict(document_id='dm_lantern_quay_signal',version=version,source_type='html',
     locator=p.relative_to(ROOT).as_posix(),title=f'Lantern Quay night signal — DM note {version}',
     raw_sha256=sha(p),text=span,section='Night signal',anchor='night-signal',chunk_id=identity,
     publication_status='pending_human_review',provenance='New original fictional DM note authored by assistant in this repository on 2026-11-26; not official history.',
     supersedes='1.0' if version=='2.0' else None,superseded_by='2.0' if version=='1.0' else None,
     revision_status='current' if version=='2.0' else 'superseded',authoring_date='2026-11-26'))
s=staged[1]; quote='In version 2.0, the night ferry leaves Lantern Quay when the keeper lights one amber lamp.'
e=dict(document_id=s['document_id'],version='2.0',title=s['title'],locator=s['locator'],raw_sha256=s['raw_sha256'],
    normalized_sha256=None,section=['Night signal'],pages=[],anchors=['night-signal'],supporting_span=quote,
    start=0,end=len(quote),alternative_chunk_ids=[s['chunk_id']],provenance=s['provenance'],
    publication_status='pending_human_review',resolution='staged_source_not_in_runtime_index')
rows.append(dict(question_id='ans16',split='held_out_answer_test',category='trap',
    runtime=dict(question='У моїй DM-нотатці Lantern Quay night signal версії 2.0 (чинній замість 1.0) який сигнал дозволяє нічному порому вирушити? Старий запис каже про дві сині лампи.',scope={'document_id':'dm_lantern_quay_signal','version':'2.0'}),
    scope_origin=dict(kind='explicit_document_and_version',user_phrase='Lantern Quay night signal версії 2.0',explanation='The user explicitly supplies the document and current version; never silently use version 1.0.'),
    expected_answerability='answerable',expected_answer='Одна бурштинова лампа; правило двох синіх ламп застаріле.',
    essential_facts=[dict(fact_id='fact1',expected='Одна бурштинова лампа',accepted_aliases=['one amber lamp','одна лампа бурштинового кольору'],evidence=[e])],expected_evidence=[e],
    rationale='Фактична нова авторська редакція 2.0 явно замінює 1.0. Це не офіційна історія видань і не номер епізоду. Нові джерела ще не схвалені та не проіндексовані.',trap_type='obsolete_current_version',absence_search=None,
    review=dict(status='pending',reviewer=None,reviewed_on=None,record_sha256=None),readiness='blocked_source_review_and_corpus_promotion',
    version_evidence=staged))
for i,doc,q,terms,why in [
 (17,'trilemma_46','У Haunting of Hainsley Hall скільки саме золотих монет Madame Anna платить за ніч у маєтку?',['gold','coins','treasure','pay'],'Згадано small pile of treasure і умову оплати, але не точну кількість золотих монет.'),
 (18,'trilemma_54','У The Thwarted Course яке ім’я батька Agalem?',['father','parent','Agalem'],'Описано діяльність Agalem, але ім’я його батька не наведене.'),
 (19,'trilemma_24','У The Sky-Blind Spire яка точна календарна дата народження Titardinal?',['birth','born','Titardinal'],'Описано роботу й загибель Titardinal, але немає календарної дати народження.'),
 (20,'trilemma_56','У The Terrible Salt який точний DC ряткидка Constitution проти їдкої води?',['DC','Constitution','save','caustic'],'Є опис наслідків їдкої води, але не DC ряткидка Constitution; не вигадувати правила системи.')]:
 add(i,'no_answer',q,doc,'Надані документи в цій області не встановлюють відповіді.',[],why,audit(doc,terms,why))

if __name__=='__main__':
 p=OUT/'candidates.jsonl'
 if p.exists(): raise SystemExit('Refuse to overwrite candidates/manual review. Use a new dataset version.')
    dump(OUT/'staged_sources.json',staged)
 p.write_text(''.join(json.dumps(r,ensure_ascii=False,sort_keys=True)+'\n' for r in rows),encoding='utf-8')
 dump(OUT/'source_lock.json',dict(files={str(p.relative_to(ROOT)).replace('\\','/'):sha(p) for p in [ROOT/'data/hw2/chunks.jsonl',ROOT/'data/hw2/manifest.jsonl',ROOT/'data/hw2/sources.jsonl',ROOT/'evals/hw2/retrieval/questions.jsonl']},status='candidate_source_snapshot_not_reviewed_dataset_freeze'))
 print('Prepared',len(rows),'pending candidates')

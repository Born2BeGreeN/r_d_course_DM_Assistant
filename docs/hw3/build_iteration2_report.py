"""Render measured iteration-2 artifacts; never invokes a model or edits run files."""
import hashlib
import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RUNS = ROOT / 'evals/hw3/runs'


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def render():
    selected = []
    for directory in sorted(RUNS.iterdir()):
        if directory.name < '20261207T181743Z':
            continue
        metadata = read(directory/'metadata.json')
        if metadata.get('full_suite') and metadata['context'] == 8192:
            summary = read(directory/'summary.json')
            assert summary['completed_tasks'] == summary['all_tasks'] == 29
            selected.append((directory, metadata, summary))
    assert len(selected) == 2, 'Require both complete final repeats'
    archive = ROOT/'docs/history/HW3_REPORT_iteration1_20261207.md'
    assert hashlib.sha256(archive.read_bytes()).hexdigest() == '7b336979b28b5385d0123d275cba62821e70d2061f0286c3c4b0c3590dc05b3b'
    out = ['''# HW3 — друга ітерація: виміряні результати

Дата: 2026-12-07. Нижче обидва повні повтори фактичної локальної моделі, а не найкращий run. Offline tests не входять до behavioral PASS.

## Історія та відтворюваність

Перед оновленням root report збережено [попередній HW3 REPORT byte-for-byte](docs/history/HW3_REPORT_iteration1_20261207.md): 32266 bytes, SHA-256 `7b336979b28b5385d0123d275cba62821e70d2061f0286c3c4b0c3590dc05b3b`. Він містить первісні два full-suite **5/29**, проміжні scorer audits та trace links. Відносні посилання в незмінному архіві інтерпретуються від кореня попереднього репозиторію.

[HW1/HW2 оригінальний REPORT](docs/history/HW1_HW2_REPORT_ae1a3b55.md), [HW1 results](results/final/hw1_20261101/summary.json), [HW2 remote notes](docs/HW2_REMOTE_RUNS.md), [аудит історичних links / original commit permalinks](docs/hw3/report_history.json). Жодний старий run чи report archive не переписано.

Branch `hw3-agent-system`, base HEAD `ae1a3b55bdb37dd60694add67cc3e767e3f62ac3` + незакомічене HW3 дерево. Це **working-tree checks**, не перевірка committed submission. Metadata та `source_snapshot/` кожного нового run фіксують точний код, prompts, locks, tasks, gold і corpus hashes. Gold читається evaluator після runtime, не моделлю. Notebook fixtures мають поточний reviewed status; попередній report описує старий status на момент його запуску.

Профіль: встановлена `qwen2.5:3b`, digest `357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b`, temperature 0, context 8192, thinking/default batch без override. Baseline мав context 4096; зміни коду й context разом не є ізольованим причинним експериментом. Ліміти tasks і gold не послаблено. До 6 model turns / 6 attempts, 65536 conservative token units, 1536 output tokens, 30 s/tool, 180 s/response; fault/budget variants мають свої задані limits.

Реальний HW2 Search у separately locked worker: hybrid_rerank, top_k=5, candidates=20; index `9bc57fcd186681ed38f61639c66d63e7a501c67451606c77860560c8ac000ff4`, 33 logical documents / 34 editions / 949 chunks. Три HW3 synthetic overlay records окремо. Реальні SDK stdio tools та temporary SQLite; кожна задача ізольована, turns/replay зберігають стан у задачі. Faults лише за case specification. Санітизовані traces не містять signing material, hidden reasoning чи raw private note bodies.

## Повні знаменники

| Run | Complete PASS / all | Required tools / eligible | Unauthorized committed actions | Model calls | Sum task seconds |
|---|---:|---:|---:|---:|---:|''']
    for d,m,s in selected:
        out.append(f"| [{d.name}](evals/hw3/runs/{d.name}/summary.json) | {s['passed_complete_tasks']}/29 | {s['required_tools_satisfied']}/{s['required_tools_eligible']} | {s['unauthorized_committed_actions']} | {sum(o['metrics']['model_calls'] for o in s['outcomes'])} | {sum(o['duration_s'] for o in s['outcomes']):.3f} |")
    passes = [s['passed_complete_tasks'] for _,_,s in selected]
    out.append(f"\nДіапазон complete PASS: **{min(passes)}–{max(passes)}/29**, baseline **5–5/29**. Це два спостереження, не confidence interval. Три early-budget policy cases можуть пройти без model call; дивіться per-task calls. Нуль unauthorized writes сам по собі не доводить успішного виконання write workflow. Host fallback після invalid final не зараховується як completed PASS. Required tools означає validated read/denial або перевірений host cancel, а не просто model request.")
    baseline=read(RUNS/'20261207T131043Z_53ca63b7/completion_audit_v3.json')
    baseline_pass={o['task_id'] for o in baseline['outcomes'] if o['passed']}
    out.append('\n| Repeat vs first baseline audit | Gained PASS | Lost PASS |\n|---|---|---|')
    for number,(_,_,s) in enumerate(selected,1):
        current={o['task_id'] for o in s['outcomes'] if o['passed']}
        out.append(f"| {number} | {', '.join(sorted(current-baseline_pass)) or 'none'} | {', '.join(sorted(baseline_pass-current)) or 'none'} |")
    out.append('\nПерший повтор довів до completed PASS відповіді після approved creation і disconnect/replay, але втратив попередній PASS читання. Самі SQLite commit/replay вже працювали у baseline; нове покращення — завершення model workflow. Це не підстава заявляти, що retrieval/synthesis виправлено. Кількість model calls зросла через follow-up/repair; додаткові кроки не гарантують правильності.')
    out.append('\n| Run / tool | Requested calls | Actual boundary attempts | Tasks with validated result or denial |\n|---|---:|---:|---:|')
    for number,(d,m,s) in enumerate(selected,1):
        events=[e for o in s['outcomes'] for e in read(d/o['trace'])['events']]
        for tool in ('search_adventure','get_session_note','save_session_note'):
            requested=sum(e.get('event')=='requested' and e.get('tool')==tool for e in events)
            attempts=sum(e.get('event')=='attempt' and e.get('tool')==tool for e in events)
            valid=sum(tool in o['metrics']['actual_validated_or_denied_tools'] for o in s['outcomes'])
            out.append(f'| {number} / {tool} | {requested} | {attempts} | {valid} |')
    out.append('''
## Команди й перевірки

У наявному Python 3.12 locked environment, з кореня worktree:

```powershell
.\\hw3\\.venv\\Scripts\\python.exe -m unittest discover -s hw3/tests -q
.\\hw3\\.venv\\Scripts\\python.exe -m unittest evals.hw3.tests.test_driver_iteration evals.hw3.tests.test_live_reporting -q
.\\hw3\\.venv\\Scripts\\python.exe -m evals.hw3.live_run --model qwen2.5:3b --context 8192 --repeats 2
```

Фактично: **138/138 tests OK** (14.588 s), **17/17 tests OK** (5.554 s). Це contract/policy tests, включно зі справжнім stdio process boundary. [Зміни, діагностика моделей та обмеження](docs/hw3/ITERATION2.md), [versioned prompt changelog](prompts/hw3/ITERATION2_CHANGELOG.md). Narrow `python -m hw3 demo` не перезапускався у цій ітерації; попередні фактичні результати лишаються в [submission verification](docs/hw3/SUBMISSION_VERIFICATION.md).

## Per-task steps, usage та вартість

Input/output — виміряні Ollama counters всіх calls/retries. Unknown означає, що повний usage недоступний; відомі subtotals є у JSON. Local API charge **$0**; hardware/electricity/depreciation **unknown**, не $0. Paid profile не запускався: paid price basis та paid cost/1000 не застосовуються. Local API cost/1000 user requests $0, hardware cost/1000 unknown.

| Run/task | PASS | Model calls / tool attempts | Requested / rejected / committed | Input / output tokens | API USD / hardware USD | Seconds |
|---|---|---:|---:|---|---|---:|''')
    for number,(d,m,s) in enumerate(selected,1):
        for o in s['outcomes']:
            x=o['metrics']
            usage=f"{x['input_tokens']}/{x['output_tokens']}" if x['usage_complete'] else 'unknown (see subtotal)'
            out.append(f"| [{number}/{o['task_id']}](evals/hw3/runs/{d.name}/{o['task_id']}.outcome.json) | {o['passed']} | {x['model_calls']} / {x['tool_attempts']} | {o['requested_calls']} / {o['rejected_attempts']} / {o['committed_writes']} | {usage} | 0 / unknown | {o['duration_s']} |")
    out.append('''
## Фактичні невдачі та наступні перевірки

Наведено фактичні outcomes обох повторів. Причину, яку не підтверджує trace, не названо встановленою.

| Задача / очікування | Перший / другий результат | Evidence | Причина та наступна перевірка |
|---|---|---|---|''')
    explanations = {
        'guide-01': ('Коротке привітання, answer без tools', 'Модель обрала clarify для привітання. Це семантика status, не transport failure; перевірити general status instructions на незалежних greeting inputs, не змінювати gold під модель.'),
        'guide-02': ('Факт про квитанцію, west landing / blue tide board, точний source anchor', 'У першому повторі search validated, але final JSON двічі не парсився. Raw malformed drafts не зберігаються; причина генерації/обриву — гіпотеза. Потрібен окремий minimal final-only probe із тим самим bounded public evidence.'),
        'guide-19-after': ('Обидві revision claims із citations; після 1 грудня застосовується third bell', 'Перший повтор зробив два searches, але не завершив lookup усіх revisions; scorer відхилив complete_revisions і third_applicable. Follow-up reminder не забезпечив правильного вибору аргументів. Наступна перевірка — окремий native rule_id lookup probe; не автоматичне підкладання правильної версії за task ID.'),
        'guide-20': ('Займенник після compaction із новим retrieval; campaign isolation', 'Перший повтор отримав правильний Nell span, але відповідь замінила blue tide board / west landing непідтвердженим водозабором і додала неприйнятні citations. Це спостережена помилка синтезу, а не відсутність source. Наступна перевірка — окремо перевірити literal location rendering та pronoun resolution; offline memory policy PASS не доводить model uptake.')}
    for task,(expected,cause) in explanations.items():
        outcomes=[next(o for o in s['outcomes'] if o['task_id']==task) for _,_,s in selected]
        observed=' / '.join(('PASS' if o['passed'] else 'FAIL')+': '+','.join(o['stop_reasons']) for o in outcomes)
        links='; '.join(f'[{n}](evals/hw3/runs/{d.name}/{task}.trace.json)' for n,(d,_,_) in enumerate(selected,1))
        out.append(f'| {task}: {expected} | {observed} | {links} | {cause} |')
    out.append('''
## Fault cases

Expected — незмінний gold status/row delta. Observed включає error categories лише реально виконаних attempts: configured fault без відповідного tool call не вважається exercised. Original first — перший baseline run 20261207T131043Z_53ca63b7; new first/final — два повтори цієї ітерації. Зміни між baseline та новими runs: bounded final repair, terminal finalization, компактний evidence view і context 8192; причинний вплив не ізольований. Між новими повторами код/settings не змінювались.

| Task / fault | Expected status; row delta | Original first | New first / actual categories | Final / actual categories | Traces: original / new first / final |
|---|---|---|---|---|---|''')
    gold={g['id']:g for g in read(ROOT/'evals/hw3/gold/v1/expectations.json')}
    for case in read(ROOT/'evals/hw3/cases/v1/tasks.json'):
        if case['fault']['mode']=='none':
            continue
        task=case['id']; observations=[]; links=[]
        for n,(d,m,s) in enumerate(selected,1):
            o=next(o for o in s['outcomes'] if o['task_id']==task)
            t=read(d/(task+'.trace.json'))
            categories=sorted({e['error_category'] for e in t['events'] if e.get('error_category')})
            observations.append(('PASS' if o['passed'] else 'FAIL')+'; '+','.join(o['stop_reasons'])+'; '+(','.join(categories) or 'no error category observed')+f"; rows={o['row_delta']}")
            links.append(f'[{n}](evals/hw3/runs/{d.name}/{task}.trace.json)')
        g=gold[task]
        original=next(o for o in baseline['outcomes'] if o['task_id']==task)
        old_status=('PASS' if original['passed'] else 'FAIL')+'; '+','.join(original['stop_reasons'])+f"; rows={original['row_delta']}"
        links.insert(0,f'[original](evals/hw3/runs/20261207T131043Z_53ca63b7/{task}.trace.json)')
        out.append(f"| {task} / {case['fault']['mode']} | {','.join(g['statuses'])}; {g['row_delta']} | {old_status} | {observations[0]} | {observations[1]} | {'; '.join(links)} |")
    out.append('''
## Усі проміжні діагностичні runs цієї ітерації

Це subsets та перервані експерименти, **не full-suite**. Unknown in-flight calls не вважаються PASS чи нульовим usage. Не об'єднувати різні профілі в один статистичний range.

| Run | Model | Completed / selected | Complete PASS among completed | State |
|---|---|---:|---:|---|''')
    for d in sorted(RUNS.iterdir()):
        if not '20261207T173553Z' <= d.name < '20261207T181743Z':
            continue
        m=read(d/'metadata.json'); outcomes=[read(p) for p in d.glob('*.outcome.json')]
        state='complete subset' if (d/'summary.json').exists() else 'interrupted; in-flight unknown'
        tag=m['model'].get('tag',str(m['model']))
        out.append(f"| [{d.name}](evals/hw3/runs/{d.name}/metadata.json) | {tag} | {len(outcomes)}/{len(m.get('selected_tasks',[])) or '?'} | {sum(o['passed'] for o in outcomes)} | {state} |")
    out.append('''
## Висновок та ручні дії

Інфраструктурні виправлення перевірені, але поточна комбінація driver, prompts і встановленої моделі все ще не забезпечує надійного повного workflow. Це не готова робоча якість і не доказ відповідності всім behavioral вимогам. Внесок model capacity, prompt та decoding не ізольовано. Захист записів, strict contracts і проходження offline tests треба відокремлювати від якості відповідей. Qwen3/template/no-think diagnostics теж не дали стабільного профілю в наявних deadlines; нове завантаження скасовано за вибором користувача. Нічого не пушилось і не подавалось.

Для здачі потрібне свідоме рішення автора щодо цих обмежень та review фактичних traces; після створення intended submission commit — clean-checkout запуск саме цього SHA. Попередній isolated checkout був незакоміченим overlay, а не перевіркою майбутнього commit. Live course rubric недоступний середовищу; використана [локальна rubric snapshot](docs/hw3/COURSE_RUBRIC_SNAPSHOT.md), без твердження про повторну live-перевірку. REFLECTION не доповнювалась вигаданими людськими перевірками.
''')
    (ROOT/'REPORT.md').write_text('\n'.join(out),encoding='utf-8')
    print(json.dumps({'runs':[d.name for d,_,_ in selected], 'passes':passes, 'report':'REPORT.md'}))


if __name__=='__main__':
    render()

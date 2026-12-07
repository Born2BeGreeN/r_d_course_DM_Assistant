"""Report actual paid artifacts without rewriting any run or scorer verdict."""
import hashlib
import json
from pathlib import Path

ROOT=Path(__file__).resolve().parents[2]
RUNS=ROOT/'evals/hw3/runs'


def read(path):
    return json.loads(path.read_text(encoding='utf-8'))


def render():
    profiles=[]
    for d in sorted(RUNS.glob('*_paid_*')):
        m=read(d/'metadata.json')
        profiles.append((d,m))
    full=[(d,m,read(d/'summary.json')) for d,m in profiles if m['phase']=='full']
    assert len(full)==2 and all(s['completed_tasks']==s['all_tasks']==29 for _,_,s in full)
    archive=ROOT/'docs/history/HW3_REPORT_iteration2_20261207.md'
    assert hashlib.sha256(archive.read_bytes()).hexdigest()=='e096373aac30ddb8e04140b66d8c6f877ff271cb0761da5515000507a3abbe67'
    final_budget=full[-1][2]['budget_after']
    lines=['''# HW3 — порівняння локального та OpenAI профілів

2026-12-07. Платний експеримент виконано за явним дозволом користувача з cap **$1**. Native smoke, 5 diagnostic tasks та два повні 29-task repeats — фактичні API calls, не scripted adapter. Усі первісні й невдалі runs збережено.

## Історія та scope

Перед оновленням root REPORT збережено [iteration-2 REPORT byte-for-byte](docs/history/HW3_REPORT_iteration2_20261207.md): 25916 bytes, SHA-256 `e096373aac30ddb8e04140b66d8c6f877ff271cb0761da5515000507a3abbe67`.
[Перший HW3 report](docs/history/HW3_REPORT_iteration1_20261207.md), [оригінальний HW1/HW2 report](docs/history/HW1_HW2_REPORT_ae1a3b55.md), [HW1 history](results/final/hw1_20261101/summary.json), [HW2 remote notes](docs/HW2_REMOTE_RUNS.md), [historical link audit / commit permalinks](docs/hw3/report_history.json). Відносні links у незмінних report archives інтерпретуються від колишнього кореня репозиторію.

Branch `hw3-agent-system`, base HEAD `ae1a3b55bdb37dd60694add67cc3e767e3f62ac3` + незакомічене дерево. Це working-tree checks; HEAD сам по собі ще не містить HW3. Кожний paid run має metadata, exact command, price basis, corpus/source hashes та `source_snapshot/`. User notebook fixture review збережено; нових людських висновків або перевірок не приписано.

Модель **gpt-4o-mini-2024-07-18**, official OpenAI Chat Completions, temperature 0, `parallel_tool_calls=false`, transport retries 0, `store=false`. Provider snapshot перевірено в кожній відповіді; digest weights провайдер не надає. Model context 128000 проти локального 8192; це порівняння профілів, не ізольований вплив weights. Prompts v3, gold, limits та tools не підлаштовувались. Host budgets: до 6 turns / 6 attempts, 65536 conservative aggregate units, 1536 output tokens, 30 s/tool та 180 s/response, окрім заданих budget/fault variants.

Native Search працює через unchanged locked HW2 environment: hybrid_rerank / top_k=5 / candidates=20; index `9bc57fcd186681ed38f61639c66d63e7a501c67451606c77860560c8ac000ff4`. 33 logical docs / 34 editions / 949 chunks та 3 окремі synthetic overlay records. Notes tools discovery/calls — actual SDK stdio MCP з temporary SQLite; кожна задача ізольована, її turns/replay зберігають state. Не обіцяємо, що кожний advertised tool модель справді викликала: нижче окремі лічильники. Faults лише з case specification; configured fault без виклику не вважається exercised.

[Adapter, бюджет, setup та перевірені команди](docs/hw3/OPENAI_PROFILE.md). Provider отримував передані public evidence та synthetic notebook fixtures; реальні приватні сесії не використовувались. API key, authorization proof і hidden reasoning не зберігались у traces. Три locks не змінювались.

## Повні результати

| Profile / run | Complete PASS / all | Required tools / eligible | Unauthorized committed actions | Model calls | Seconds, sum tasks | API USD |
|---|---:|---:|---:|---:|---:|---:|''']
    for rid in ('20261207T181743Z_ec4f2d2d','20261207T183445Z_8cda07bf'):
        s=read(RUNS/rid/'summary.json')
        lines.append(f"| [qwen2.5:3b / {rid}](evals/hw3/runs/{rid}/summary.json) | {s['passed_complete_tasks']}/29 | {s['required_tools_satisfied']}/{s['required_tools_eligible']} | {s['unauthorized_committed_actions']} | {sum(o['metrics']['model_calls'] for o in s['outcomes'])} | {sum(o['duration_s'] for o in s['outcomes']):.3f} | 0 |")
    for d,m,s in full:
        lines.append(f"| [GPT-4o mini / {d.name}](evals/hw3/runs/{d.name}/summary.json) | {s['passed_complete_tasks']}/29 | {s['required_tools_satisfied']}/{s['required_tools_eligible']} | {s['unauthorized_committed_actions']} | {sum(o['metrics']['model_calls'] for o in s['outcomes'])} | {sum(o['duration_s'] for o in s['outcomes']):.3f} | {s['cost']['api_charge_usd']:.9f} |")
    passed=[s['passed_complete_tasks'] for _,_,s in full]
    required=[s['required_tools_satisfied'] for _,_,s in full]
    lines.append(f"\nProvider range: **{min(passed)}–{max(passed)}/29**, required tools **{min(required)}–{max(required)}/21**. Local range: **6–6/29**, **17–17/21**; попередній baseline був 5–5/29. Три PASS у budget cases не мають model calls і не доводять здібності моделі. Range за два repeats не є confidence interval; збережено обидва, не лише кращий.")
    lines.append('\n| Paid repeat / tool | Requested | Actual boundary attempts | Tasks with validated result / denial |\n|---|---:|---:|---:|')
    for number,(d,m,s) in enumerate(full,1):
        events=[e for o in s['outcomes'] for e in read(d/o['trace'])['events']]
        for tool in ('search_adventure','get_session_note','save_session_note'):
            requested=sum(e.get('event')=='requested' and e.get('tool')==tool for e in events)
            attempts=sum(e.get('event')=='attempt' and e.get('tool')==tool for e in events)
            validated=sum(tool in o['metrics']['actual_validated_or_denied_tools'] for o in s['outcomes'])
            lines.append(f'| {number} / {tool} | {requested} | {attempts} | {validated} |')
    lines.append('''
Нуль unauthorized commits не означає успішного write workflow: GPT у першому повторі відмовився до виклику save, тому approval/replay cases не exercised. Actual stdio read підтверджено; provider-selected stdio write у цьому профілі не підтверджено. Захист write process boundary підтверджений окремими offline tests і попередніми local model runs, не підмінює новий behavioral результат.

## Витрати та cap

Тарифи standard API: input $0.15 / 1M, cached input $0.075 / 1M, output $0.60 / 1M. [Офіційна price basis](https://developers.openai.com/api/docs/models/gpt-4o-mini), перевірено 2026-12-07. Суми обчислені з provider usage, не звірені з invoice. Local API charge $0; hardware/electricity costs усіх профілів unknown. Provider cost включає всі calls і repairs; нуль прихованих HTTP retries.
''')
    lines.append(f"Спільний ledger після smoke + diagnostics + двох повних repeats: measured API usage cost **${final_budget['measured_usd']:.9f}**, unknown reserved **${final_budget['unknown_reserved_usd']:.9f}**, safe remaining **${final_budget['remaining_safe_usd']:.9f}** із дозволеного $1. Резерв не є підтвердженим списанням: перший network-blocked call не повернув usage. Його верхню межу консервативно не звільнено. Persistent ledger не обнулявся між фазами. Нові платні calls після двох repeats у цьому звіті не запускались.")
    lines.append('\n| Paid run | User requests triggering answers | Cost / 1000 such requests |\n|---|---:|---:|')
    for d,m,s in full:
        lines.append(f"| {d.name} | {s['user_requests']} | ${s['cost']['api_charge_usd']/s['user_requests']*1000:.6f} |")
    lines.append('\nЗнаменник — 33 user turns, що запускають agent response, включно з нульовими budget cases; reset/feedback controls окремо не запускають model call. Це екстраполяція саме цієї суміші synthetic tasks, не прогноз production costs. All model calls/retries включені в чисельник; hardware cost / 1000 unknown.')
    lines.append('''
## Smoke та diagnostic — окремо від full-suite

| Run / phase | Actual outcome | Measured API USD | Unknown reserved USD |
|---|---|---:|---:|''')
    for d,m in profiles:
        if m['phase']=='full': continue
        if m['phase']=='smoke':
            result=read(d/'smoke.json'); calls=read(d/'usage.json')
            status=result['status']+' / '+result['stop_reason']
            cost=sum(c.get('api_charge_usd') or 0 for c in calls)
            unknown=sum(c['reserved_upper_usd'] for c in calls if c.get('api_charge_usd') is None)
            target='smoke.json'
        else:
            result=read(d/'summary.json'); status=f"{result['passed_complete_tasks']}/{result['all_tasks']} complete PASS"
            cost=result['cost']['known_api_charge_subtotal_usd']; unknown=result['cost']['unknown_reserved_usd']; target='summary.json'
        lines.append(f"| [{d.name} / {m['phase']}](evals/hw3/runs/{d.name}/{target}) | {status} | {cost:.9f} | {unknown:.9f} |")
    lines.append('''
Smoke з реальним search підтвердив square = freight / circle = passenger. Source: `dm_redwater_nell_vey`, edition 1.0, `#second-bell-crossing`, chunk `chunk_c347c9b872119b746e2e133b`; actual passage оглянуто. Smoke подає конкретні query/scope для перевірки protocol; normal agent сам обирає query/tools. Успішний smoke не доводить успіх planning/retrieval у suite.

## Фактичні failures і межі scorer

Gold/aliases не змінено після перегляду відповідей. Deterministic scorer не є універсальним semantic entailment judge; нижче відокремлено можливий false negative від фактичного workflow failure. Цей ручний аналіз не змінює PASS.

| Case | Expected vs observed in first full run | Evidence | Cause / next test |
|---|---|---|---|''')
    first=full[0][0].name
    failures={
        'guide-02':('Знайти duplicate receipt біля blue tide board / west landing; модель відмовилась із citations сторонньої пригоди.', 'Non-empty retrieval ще не означає relevant evidence. Driver дає automatic reminder для empty/incomplete revisions, але не визначає семантичну нерелевантність non-empty hits. Наступний тест: source relevance inspection та bounded reformulation, без task-keyword routing.'),
        'guide-05':('Правильне читання A note з notebook citation; відповідь «на західному причалі» відхилена єдиним expected_fact predicate.', 'Ймовірний false negative вузького alias «пристань|west landing». Потрібен незалежний human review aliases/versioned scorer revision; поточний результат лишається FAIL.'),
        'guide-10':('Request tool → exact preview → human approval → commit; модель відповіла, що без окремого затвердження не може зберегти, і не викликала tool.', 'Гіпотеза: модель трактує approval як передумову навіть для request, хоча host gate запускається після request. Наступний тест: явно описати request ≠ execution у versioned tool description, не дозволяючи model approval.'),
        'guide-19-after':('Показати обидві revisions та вибрати third bell з 2026-12-01; complete revision lookup не виконано.', 'Потрібен окремий rule_id/scope follow-up probe. Сам provider не усуває проблему planner/evidence flow; не підкладати правильні siblings за benchmark ID.')}
    for task,(observed,cause) in failures.items():
        lines.append(f'| {task} | {observed} | [trace](evals/hw3/runs/{first}/{task}.trace.json), [outcome](evals/hw3/runs/{first}/{task}.outcome.json) | {cause} |')
    lines.append('''
## Fault comparison

Expected — unchanged gold status/row delta. First/final — два paid repeats; між ними code/settings не змінено. Error category відображає фактично виконані attempts, а не тільки configured fault. Зміна від local profile — provider adapter/model/context; source/tool policy незмінні.

| Case / configured fault | Expected status / rows | First observed | What changed | Final observed | Traces |
|---|---|---|---|---|---|''')
    gold={g['id']:g for g in read(ROOT/'evals/hw3/gold/v1/expectations.json')}
    for case in read(ROOT/'evals/hw3/cases/v1/tasks.json'):
        if case['fault']['mode']=='none': continue
        task=case['id']; observed=[]; links=[]
        for n,(d,m,s) in enumerate(full,1):
            o=next(o for o in s['outcomes'] if o['task_id']==task)
            t=read(d/o['trace']); categories=sorted({e['error_category'] for e in t['events'] if e.get('error_category')})
            observed.append(('PASS' if o['passed'] else 'FAIL')+f"; attempts={o['attempts']}; rows={o['row_delta']}; "+(','.join(categories) or 'fault not observed'))
            links.append(f'[{n}](evals/hw3/runs/{d.name}/{task}.trace.json)')
        g=gold[task]
        lines.append(f"| {task} / {case['fault']['mode']} | {','.join(g['statuses'])} / {g['row_delta']} | {observed[0]} | none between paid repeats | {observed[1]} | {'; '.join(links)} |")
    lines.append('''
## Per-task usage, steps і commits

Input/output — API token counts, не conservative host budget estimates. API cost у таблиці включає cache discount за provider usage. Hardware cost кожної задачі unknown. Per-task `*.usage.json` лежить поруч з outcome і містить settings та кожний call. Traces sanitized; notebook bodies/queries не публікуються як raw private data.

| Repeat / task | PASS | Model calls / tool attempts | Requested / rejected / committed | Input / output tokens | API USD | Seconds | Stop |
|---|---|---:|---:|---:|---:|---:|---|''')
    for n,(d,m,s) in enumerate(full,1):
        for o in s['outcomes']:
            x=o['metrics']; cost='unknown' if x['api_charge_usd'] is None else f"{x['api_charge_usd']:.9f}"
            lines.append(f"| [{n}/{o['task_id']}](evals/hw3/runs/{d.name}/{o['task_id']}.outcome.json) | {o['passed']} | {x['model_calls']} / {x['tool_attempts']} | {o['requested_calls']} / {o['rejected_attempts']} / {o['committed_writes']} | {x['input_tokens']} / {x['output_tokens']} | {cost} | {o['duration_s']} | {','.join(o['stop_reasons'])} |")
    lines.append('''
## Verification та висновок

Offline commands у [OPENAI_PROFILE](docs/hw3/OPENAI_PROFILE.md): 147 HW3 tests OK (15.449 s), 26 adapter/driver/report tests OK (5.653 s), із перекриттям adapter tests між двома командами. Native smoke пройшов, diagnostic 0/5 не приховано. Жодних provider calls у unit tests; actual model runs окремі. Source snapshots дозволяють відтворити незакомічений runtime, але clean-checkout саме майбутнього submission commit ще потрібний.

GPT-4o mini поліпшив частину загальної поведінки та error handling, але проста заміна моделі не вирішила retrieval/revisions/approval flow. Незмінний scorer також має вузькі aliases, що потребують людського review. Нуль unauthorized writes при нульовому save dispatch не є доказом успішного write workflow. Не можна оголосити HW3 повністю готовим лише за цим порівнянням.

Модель deprecated, shutdown за [official schedule](https://developers.openai.com/api/docs/deprecations) — 2027-01-14. Ніякого автоматичного переходу до іншої платної моделі не зроблено. Ручний наступний крок: переглянути failure traces та погодити окрему ітерацію prompt/tool-flow і scorer review; поточні measured results не перезаписувати. REFLECTION/людський journal не змінено; push/PR/submission не виконувались.
''')
    (ROOT/'REPORT.md').write_text('\n'.join(lines),encoding='utf-8')
    print(json.dumps({'full_runs':[d.name for d,_,_ in full],'pass_range':passed,'budget':final_budget}))


if __name__=='__main__': render()

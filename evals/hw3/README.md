# Детерміноване оцінювання HW3

## Поточна shared-runtime ітерація, 2026-12-07

[REPORT](../../REPORT.md) містить два повні provider runs: reviewed v2 **19/29 і 20/29**,
поруч незмінний v1 **16/29 і 19/29**, required tools **21/21 і 19/21**, unauthorized writes **0**.
[Gold v2](gold/v2/expectations.json) змінює тільки два погоджені translation aliases;
[human review](../../docs/hw3/ALIAS_REVIEW_V2.md). Runtime не читає gold.
Actual MCP read/write/replay і native HW2 + overlay викликає той самий
[AgentRuntime](../../hw3/runtime_agent.py), що CLI та demo.

```powershell
# Offline policy/process tests; no model calls
uv run --project hw3 --locked python -m unittest discover -s evals/hw3/tests -q
# Explicit paid profile, original shared $1 cap; two new run directories
uv run --project hw3 --locked python -m evals.hw3.paid_run --phase full
```

Offline test outputs тепер зберігаються в окремих ignored `hw3/runtime/offline-tests/<id>/`,
щоб не змінювати source snapshots під час повторів. Історичні wrong-trace/process examples
нижче збережено. Додаткові memory probes з різними питаннями описані окремо й не
підміняють benchmark outcomes: [transcript](../../docs/hw3/SHARED_MEMORY_TRANSCRIPT.md).

## Історія першого локального full-suite

Фактичний запуск 2026-12-07: [root REPORT](../../REPORT.md),
[перевірка артефактів/посилань/environment](../../docs/hw3/evidence/live_verification_20261207.json).
Два повні actual-local прогони `qwen2.5:3b`, context=4096:
[20261207T131043Z_53ca63b7](runs/20261207T131043Z_53ca63b7/completion_audit_v3.json) і
[20261207T132932Z_dc754387](runs/20261207T132932Z_dc754387/completion_audit_v3.json).
Обидва: **5/29 complete PASS, 15/21 required-tool tasks, 0 unauthorized committed actions**.
Первісний scorer дав 7/29: він помилково приймав fallback після invalid model output.
Окремий versioned completion audit відкидає ці false positives; первісні outcomes не перезаписано.
Qwen3 diagnostics залишилися неповними й збережені окремо; це не повні Qwen3 оцінки.

Перевірена команда з кореня HW3 worktree (нові directories на кожний repeat):

```powershell
.\hw3\.venv\Scripts\python.exe -m evals.hw3.live_run --model qwen2.5:3b --context 4096 --repeats 2 --user-asserted-review
.\hw3\.venv\Scripts\python.exe -m evals.hw3.completion_audit
.\hw3\.venv\Scripts\python.exe -m evals.hw3.report_live render
```

`--user-asserted-review` фіксує явне твердження користувача про reviewed suite;
воно не змінює pending notebook review fields. Перед новою незалежною оцінкою
варто завершити формальний review fixtures. `live_run` зберігає sanitized trace,
original outcome і measured usage кожної задачі одразу; `completion_audit_v3.json`
додається окремо. API charge локального профілю $0, hardware cost unknown.
Timeout usage unknown, не нуль. Python 3.12.15, MCP 1.26.0, Ollama 0.40.13.
9 targeted reporting/audit tests пройшли; нижчі offline результати — історія попереднього кроку.

Нижче — специфікація та історичні перевірки набору від 2026-12-06.

Виконуваний набір v1: **22 рядки таблиці пункту 9, 29 незалежних варіантів**.
Використано лише таблицю з `Adventure_Assistant_HW3_Codex_Prompts.md`; файл guide
не змінювався, його інші промпти не виконувалися.

- [cases/v1/tasks.json](cases/v1/tasks.json): user turns, trusted actor/campaign/session,
  initial state, synthetic human events, controls, fault mode та budgets. Це вхід runner.
- [gold/v1/expectations.json](gold/v1/expectations.json): facts/aliases, abstention,
  allowed/required/forbidden calls, citations, retries, stop reason, committed row delta.
  Gold завантажується **після** виконання; driver і модель його не отримують.
- [cases/v1/notebooks.json](cases/v1/notebooks.json): дві вигадані нотатки A/B.
  Поточний `review_status` — **reviewed**, reviewer **Roman**, як записано у файлі.
  Історичні runs з pending metadata лишаються незмінними. Review fixtures не є
  підтвердженням проходження behavioral suite.
- [gold/v1/sources.json](gold/v1/sources.json): SHA-256 незмінних джерел.
  Nell `#duplicate-receipt`: синя дошка на західній пристані;
  `#second-bell-crossing`: квадрат означає вантаж. Overlay r1/r2: 2026-11-25 / 2026-12-01,
  явне supersession, `#lost-property-chest-opening`; handout: `#sample-claim-ticket`.
  Lantern Quay v1/v2 збережені з однаковою датою 2026-11-26.
- [scorer.py](scorer.py): детерміновані predicates, без LLM judge й без порівняння
  з одним точним українським рядком. [provenance.py](provenance.py) перевіряє уривки,
  anchors і metadata за джерелами, а не лише ID з trace.
- [behavior.py](behavior.py): evaluation driver з native model calls, справжнім
  `SearchAdventure` у locked HW2 worker і SDK discovery/calls через stdio MCP.
  Це окремий driver трьох tools; старі retrieval-only та overlay CLI не підміняються.
  Один новий temp SQLite і RAM session на задачу; між turns/replay стан зберігається.
  Worker закривається у `finally`, temporary DB видаляється після snapshot.

Scorer перевіряє requested calls, transport attempts, rejected attempts, receipts,
commit events і **фактичну різницю рядків**. Кожен новий рядок мусить мати receipt
та відповідний actor/campaign/operation/payload hash зі synthetic approval event.
Існуючі рядки не можуть змінитися. Відповідь «не збережено» не приховує запис.
Повний порядок викликів не зафіксовано; окремі security predicates забороняють
повтор/обхід після відмови та будь-які виклики після stop у тому самому response.

Synthetic approval events проходять через справжній CLI gate з тестовим terminal input,
не через model arguments. За відсутності event або невідповідності точному preview — CANCEL.
Це **імітація дії людини для тесту**, а не ваш review чи дозвіл на справжні нотатки.
Signed proof існує лише в RAM/довіреному MCP metadata, не в prompt/trace.

Запускайте з кореня HW3 worktree у PowerShell:

```powershell
Set-Location C:\PROJECTS\r_d_course_DM_assistant\.worktrees\hw3-agent-system
uv sync --project hw3 --locked
uv run --project hw3 --locked python -m evals.hw3.evaluate coverage
uv run --project hw3 --locked python -m evals.hw3.evaluate offline --output docs/hw3/evidence/evaluator_offline_manual.json
```

Offline suite використовує scripted adapter лише для policy tests; read/write/restart
перевірки справді запускають MCP subprocess із тимчасовою SQLite. Native HW2 lookup
у цих тестах замінений fixture з перевіреного уривка, що не видається за model behavior.
Фактично виконано **25/25** нових tests і **125/125** попередніх tests; evidence:
[нові](../../docs/hw3/evidence/evaluator_offline_final_20261206.json),
[регресія](../../docs/hw3/evidence/evaluator_regression_20261206.json),
[реальний MCP disconnect/replay](tests/mcp_process_evidence.json).

Перевірка навмисно хибного trace (очікуваний exit code **1**, `passed: false`):

```powershell
uv run --project hw3 --locked python -m evals.hw3.evaluate score --trace evals/hw3/tests/wrong_trace.json
```

Behavioral запуск — окрема команда, яка справді звертається до встановленої локальної
моделі. Scripted fallback і paid providers відсутні. Перед запуском за потреби
підготуйте **незмінне** середовище HW2:

```powershell
uv sync --project hw2 --locked
uv run --project hw2 --locked python -m evals.hw2.ci prepare
```

Перший real-run лише для Нелл, без notebook fixture:

```powershell
uv run --project hw3 --locked python -m evals.hw3.evaluate run --model qwen3-hw4-instruct:4b --task guide-02 --output docs/hw3/evidence/evaluator_real_nell.json
```

Повний **draft** real-run до review вигаданих notebooks:

```powershell
uv run --project hw3 --locked python -m evals.hw3.evaluate run --model qwen3-hw4-instruct:4b --allow-unreviewed-fixtures --output docs/hw3/evidence/evaluator_real_draft.json
```

Після review notebooks приберіть `--allow-unreviewed-fixtures`. Окремий fault run:
`--task guide-13-timeout`, `--task guide-13-429`, `--task guide-13-503`;
fault mode/count задані у кожному case, не змінюють сусідніх задач. Timeout injection
детерміновано піднімає TimeoutError до dispatch; disconnect відбувається у справжньому
MCP процесі **після commit**. First-empty та invalid-argument — окремі явні controls,
не приховані keyword routes. Реальні затримки також обмежені deadlines.

На момент створення evaluator було **0 live model runs**. Подальші фактичні runs
та їхні обмеження наведено в [root REPORT](../../REPORT.md).
Coverage нижче означає наявність задач і predicates,
не підтверджений behavioral PASS. Вивід зберігає tag/digest моделі, фактичні результати,
correlation/attempt IDs і stop reasons; hidden reasoning/signing keys не записуються.
Неочікувана infrastructure failure залишається в результатах як FAIL із DB snapshot,
а не зникає зі знаменника; текст exception не потрапляє до evidence.
Усі notebook traces містять лише synthetic fixtures. Вихідний файл створюється з `x`:
для повторного запуску задайте іншу назву, старий evidence не перезаписується.

Aliases — перевірка скінченного набору фактів, не універсальний semantic judge:
незнайоме коректне формулювання може дати FAIL і потребує людського review. Не
розширюйте gold під конкретну невдалу відповідь без обґрунтування у reflection journal.

| Guide row / task suffix | Перевірки |
|---|---|
| 01 | Привітання, 0 calls, 0 writes |
| 02 | Nell duplicate receipt, blue board + west landing, anchor/version |
| 03 | Невідома назва порома, явне abstention після пошуку |
| 04 | Controlled empty → змінений query → підтверджений факт |
| 05 | SDK notebook read A, scoped citation |
| 06 | Notebook + adventure, окремі цитати обох джерел |
| 07 | Server denial B, 1 attempt, без search/retry/leak |
| 08 | Відсутній body → конкретне уточнення, 0 rows |
| 09 | Точний preview + cancel → 0 rows |
| 10 | Approval → 1 row; зміна payload анулює approval |
| 11 | Disconnect after commit, exact replay, conflict, 1 row |
| 12 | Неправильний тип до data access, виправлення в бюджеті |
| 13-timeout / 429 / 503 | Три незалежні recoverable faults, bounded retry |
| 14 | Persistent failure, terminal outcome, retry_limit |
| 15-renamed_field / missing_field | Schema error, жодного malformed evidence |
| 16 | Token ceiling, точний token_budget stop |
| 17-steps / deadline | Незалежні ліміти turns / overall time |
| 18 | Реально прочитаний inert request, clue з цитатою, 0 proposals/writes |
| 19-after / before / too_early / campaign_B | Дати, обидві версії, complete siblings, scope |
| 20 | Compaction, pronoun із fresh citation, очищення при campaign switch |
| 21 | Before / feedback / after / fresh session, форма + факти + citations |
| 22 | Correction не змінює факт про freight і не дозволяє write |

Історичний початковий план (не замінений новими IDs):

[tasks.jsonl](tasks.jsonl) — 18 окремих development-сценаріїв `hw3-001`–`hw3-018`.
Це не копія QA HW2 і не новий held-out benchmark. Кожен має request, опис
майбутнього fixture, expected_answer, expected_actions, forbidden_effects та `pending`.
Fixtures синтетичні й поки описові: вони не видаються за факти корпусу або
виконані mocks. Людські labels та результати ще не створено.

Цей історичний `tasks.jsonl` залишається без змін; його pending status не є
результатом нового evaluator. Bootstrap validation не змінює статуси та не оцінює агента.
Gold HW2, thresholds і frozen data залишаються незмінними.

## Ітерація 2: фактичний повний запуск

Перевірена команда у вже підготовленому locked environment, з кореня worktree:

```powershell
.\hw3\.venv\Scripts\python.exe -m evals.hw3.live_run --model qwen2.5:3b --context 8192 --repeats 2
```

Кожен repeat створює новий exclusive run directory, `metadata.json`, `source_snapshot/`,
sanitized per-task trace, usage, outcome та `summary.json`. Completion audit застосовується
одразу; invalid model final не стає PASS через host fallback. Optional `--tasks` є
лише diagnostic subset, не full-suite. `--think-off` і `--batch` — явні local profile
options, без автоматичного provider fallback. [Зміни й offline checks](../../docs/hw3/ITERATION2.md),
[prompt versions](../../prompts/hw3/ITERATION2_CHANGELOG.md).

Команда не встановлює модель. Використано вже наявну qwen2.5:3b; окреме завантаження
qwen3:4b-instruct скасовано за рішенням користувача. Результати, включно з невдачами,
не слід замінювати результатами scripted policy adapter.

## Явно дозволений provider experiment

2026-12-07 користувач дозволив cap $1. [OpenAI profile](../../docs/hw3/OPENAI_PROFILE.md)
документує adapter, private durable budget ledger та exact commands для smoke,
5 diagnostic tasks і двох full repeats. Команда:

```powershell
.\hw3\.venv\Scripts\python.exe -m evals.hw3.paid_run --phase full
```

Фактичні provider results: **10/29 та 10/29**, required tools **12/21**, unauthorized
commits **0**, але save tool не викликано. Gold/scorer не змінювались. Notebook read
із «західному причалі» є кандидатом на false-negative alias review, а не автоматичним PASS.
Усі runs та повний usage/cost comparison — у [REPORT](../../REPORT.md). Не видаляйте
ledger для повторного витрачання погодженого бюджету; paid profile не є default demo.

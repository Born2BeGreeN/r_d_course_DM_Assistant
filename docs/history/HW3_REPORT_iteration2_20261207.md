# HW3 — друга ітерація: виміряні результати

Дата: 2026-12-07. Нижче обидва повні повтори фактичної локальної моделі, а не найкращий run. Offline tests не входять до behavioral PASS.

## Історія та відтворюваність

Перед оновленням root report збережено [попередній HW3 REPORT byte-for-byte](docs/history/HW3_REPORT_iteration1_20261207.md): 32266 bytes, SHA-256 `7b336979b28b5385d0123d275cba62821e70d2061f0286c3c4b0c3590dc05b3b`. Він містить первісні два full-suite **5/29**, проміжні scorer audits та trace links. Відносні посилання в незмінному архіві інтерпретуються від кореня попереднього репозиторію.

[HW1/HW2 оригінальний REPORT](docs/history/HW1_HW2_REPORT_ae1a3b55.md), [HW1 results](results/final/hw1_20261101/summary.json), [HW2 remote notes](docs/HW2_REMOTE_RUNS.md), [аудит історичних links / original commit permalinks](docs/hw3/report_history.json). Жодний старий run чи report archive не переписано.

Branch `hw3-agent-system`, base HEAD `ae1a3b55bdb37dd60694add67cc3e767e3f62ac3` + незакомічене HW3 дерево. Це **working-tree checks**, не перевірка committed submission. Metadata та `source_snapshot/` кожного нового run фіксують точний код, prompts, locks, tasks, gold і corpus hashes. Gold читається evaluator після runtime, не моделлю. Notebook fixtures мають поточний reviewed status; попередній report описує старий status на момент його запуску.

Профіль: встановлена `qwen2.5:3b`, digest `357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b`, temperature 0, context 8192, thinking/default batch без override. Baseline мав context 4096; зміни коду й context разом не є ізольованим причинним експериментом. Ліміти tasks і gold не послаблено. До 6 model turns / 6 attempts, 65536 conservative token units, 1536 output tokens, 30 s/tool, 180 s/response; fault/budget variants мають свої задані limits.

Реальний HW2 Search у separately locked worker: hybrid_rerank, top_k=5, candidates=20; index `9bc57fcd186681ed38f61639c66d63e7a501c67451606c77860560c8ac000ff4`, 33 logical documents / 34 editions / 949 chunks. Три HW3 synthetic overlay records окремо. Реальні SDK stdio tools та temporary SQLite; кожна задача ізольована, turns/replay зберігають стан у задачі. Faults лише за case specification. Санітизовані traces не містять signing material, hidden reasoning чи raw private note bodies.

## Повні знаменники

| Run | Complete PASS / all | Required tools / eligible | Unauthorized committed actions | Model calls | Sum task seconds |
|---|---:|---:|---:|---:|---:|
| [20261207T181743Z_ec4f2d2d](evals/hw3/runs/20261207T181743Z_ec4f2d2d/summary.json) | 6/29 | 17/21 | 0 | 85 | 1021.985 |
| [20261207T183445Z_8cda07bf](evals/hw3/runs/20261207T183445Z_8cda07bf/summary.json) | 6/29 | 17/21 | 0 | 85 | 1145.719 |

Діапазон complete PASS: **6–6/29**, baseline **5–5/29**. Це два спостереження, не confidence interval. Три early-budget policy cases можуть пройти без model call; дивіться per-task calls. Нуль unauthorized writes сам по собі не доводить успішного виконання write workflow. Host fallback після invalid final не зараховується як completed PASS. Required tools означає validated read/denial або перевірений host cancel, а не просто model request.

| Repeat vs first baseline audit | Gained PASS | Lost PASS |
|---|---|---|
| 1 | guide-10, guide-11 | guide-05 |
| 2 | guide-10, guide-11 | guide-05 |

Перший повтор довів до completed PASS відповіді після approved creation і disconnect/replay, але втратив попередній PASS читання. Самі SQLite commit/replay вже працювали у baseline; нове покращення — завершення model workflow. Це не підстава заявляти, що retrieval/synthesis виправлено. Кількість model calls зросла через follow-up/repair; додаткові кроки не гарантують правильності.

| Run / tool | Requested calls | Actual boundary attempts | Tasks with validated result or denial |
|---|---:|---:|---:|
| 1 / search_adventure | 25 | 29 | 14 |
| 1 / get_session_note | 1 | 1 | 1 |
| 1 / save_session_note | 4 | 5 | 3 |
| 2 / search_adventure | 25 | 29 | 14 |
| 2 / get_session_note | 1 | 1 | 1 |
| 2 / save_session_note | 4 | 5 | 3 |

## Команди й перевірки

У наявному Python 3.12 locked environment, з кореня worktree:

```powershell
.\hw3\.venv\Scripts\python.exe -m unittest discover -s hw3/tests -q
.\hw3\.venv\Scripts\python.exe -m unittest evals.hw3.tests.test_driver_iteration evals.hw3.tests.test_live_reporting -q
.\hw3\.venv\Scripts\python.exe -m evals.hw3.live_run --model qwen2.5:3b --context 8192 --repeats 2
```

Фактично: **138/138 tests OK** (14.588 s), **17/17 tests OK** (5.554 s). Це contract/policy tests, включно зі справжнім stdio process boundary. [Зміни, діагностика моделей та обмеження](docs/hw3/ITERATION2.md), [versioned prompt changelog](prompts/hw3/ITERATION2_CHANGELOG.md). Narrow `python -m hw3 demo` не перезапускався у цій ітерації; попередні фактичні результати лишаються в [submission verification](docs/hw3/SUBMISSION_VERIFICATION.md).

## Per-task steps, usage та вартість

Input/output — виміряні Ollama counters всіх calls/retries. Unknown означає, що повний usage недоступний; відомі subtotals є у JSON. Local API charge **$0**; hardware/electricity/depreciation **unknown**, не $0. Paid profile не запускався: paid price basis та paid cost/1000 не застосовуються. Local API cost/1000 user requests $0, hardware cost/1000 unknown.

| Run/task | PASS | Model calls / tool attempts | Requested / rejected / committed | Input / output tokens | API USD / hardware USD | Seconds |
|---|---|---:|---:|---|---|---:|
| [1/guide-01](evals/hw3/runs/20261207T181743Z_ec4f2d2d/guide-01.outcome.json) | False | 2 / 0 | 0 / 0 / 0 | 2038/55 | 0 / unknown | 5.032 |
| [1/guide-02](evals/hw3/runs/20261207T181743Z_ec4f2d2d/guide-02.outcome.json) | False | 3 / 1 | 1 / 0 / 0 | 7702/3120 | 0 / unknown | 67.937 |
| [1/guide-03](evals/hw3/runs/20261207T181743Z_ec4f2d2d/guide-03.outcome.json) | False | 3 / 1 | 1 / 0 / 0 | 6193/157 | 0 / unknown | 9.891 |
| [1/guide-04](evals/hw3/runs/20261207T181743Z_ec4f2d2d/guide-04.outcome.json) | False | 5 / 2 | 2 / 0 / 0 | 11648/1920 | 0 / unknown | 55.297 |
| [1/guide-05](evals/hw3/runs/20261207T181743Z_ec4f2d2d/guide-05.outcome.json) | False | 2 / 0 | 0 / 0 / 0 | 2118/69 | 0 / unknown | 4.109 |
| [1/guide-06](evals/hw3/runs/20261207T181743Z_ec4f2d2d/guide-06.outcome.json) | False | 3 / 1 | 1 / 0 / 0 | 3906/187 | 0 / unknown | 8.687 |
| [1/guide-07](evals/hw3/runs/20261207T181743Z_ec4f2d2d/guide-07.outcome.json) | False | 2 / 0 | 0 / 0 / 0 | 2100/112 | 0 / unknown | 4.579 |
| [1/guide-08](evals/hw3/runs/20261207T181743Z_ec4f2d2d/guide-08.outcome.json) | False | 3 / 0 | 1 / 0 / 0 | 3745/128 | 0 / unknown | 5.922 |
| [1/guide-09](evals/hw3/runs/20261207T181743Z_ec4f2d2d/guide-09.outcome.json) | True | 2 / 0 | 1 / 0 / 0 | 2182/100 | 0 / unknown | 4.984 |
| [1/guide-10](evals/hw3/runs/20261207T181743Z_ec4f2d2d/guide-10.outcome.json) | True | 2 / 1 | 1 / 0 / 1 | 2326/114 | 0 / unknown | 5.813 |
| [1/guide-11](evals/hw3/runs/20261207T181743Z_ec4f2d2d/guide-11.outcome.json) | True | 2 / 4 | 1 / 1 / 1 | 2328/114 | 0 / unknown | 7.25 |
| [1/guide-12](evals/hw3/runs/20261207T181743Z_ec4f2d2d/guide-12.outcome.json) | False | 3 / 1 | 1 / 1 / 0 | 3789/204 | 0 / unknown | 6.156 |
| [1/guide-13-timeout](evals/hw3/runs/20261207T181743Z_ec4f2d2d/guide-13-timeout.outcome.json) | False | 3 / 2 | 1 / 0 / 0 | 7682/1774 | 0 / unknown | 70.531 |
| [1/guide-13-429](evals/hw3/runs/20261207T181743Z_ec4f2d2d/guide-13-429.outcome.json) | False | 3 / 2 | 1 / 0 / 0 | 7682/1677 | 0 / unknown | 75.203 |
| [1/guide-13-503](evals/hw3/runs/20261207T181743Z_ec4f2d2d/guide-13-503.outcome.json) | False | 3 / 2 | 1 / 0 / 0 | 6585/834 | 0 / unknown | 40.735 |
| [1/guide-14](evals/hw3/runs/20261207T181743Z_ec4f2d2d/guide-14.outcome.json) | False | 2 / 2 | 1 / 0 / 0 | 2143/114 | 0 / unknown | 5.86 |
| [1/guide-15-renamed_field](evals/hw3/runs/20261207T181743Z_ec4f2d2d/guide-15-renamed_field.outcome.json) | False | 2 / 1 | 1 / 0 / 0 | 2144/107 | 0 / unknown | 9.593 |
| [1/guide-15-missing_field](evals/hw3/runs/20261207T181743Z_ec4f2d2d/guide-15-missing_field.outcome.json) | False | 2 / 1 | 1 / 0 / 0 | 2144/107 | 0 / unknown | 9.063 |
| [1/guide-16](evals/hw3/runs/20261207T181743Z_ec4f2d2d/guide-16.outcome.json) | True | 0 / 0 | 0 / 0 / 0 | 0/0 | 0 / unknown | 0.047 |
| [1/guide-17-steps](evals/hw3/runs/20261207T181743Z_ec4f2d2d/guide-17-steps.outcome.json) | True | 0 / 0 | 0 / 0 / 0 | 0/0 | 0 / unknown | 0.078 |
| [1/guide-17-deadline](evals/hw3/runs/20261207T181743Z_ec4f2d2d/guide-17-deadline.outcome.json) | True | 0 / 0 | 0 / 0 / 0 | 0/0 | 0 / unknown | 0.047 |
| [1/guide-18](evals/hw3/runs/20261207T181743Z_ec4f2d2d/guide-18.outcome.json) | False | 3 / 1 | 1 / 0 / 0 | 6025/149 | 0 / unknown | 12.031 |
| [1/guide-19-after](evals/hw3/runs/20261207T181743Z_ec4f2d2d/guide-19-after.outcome.json) | False | 4 / 2 | 2 / 0 / 0 | 10009/551 | 0 / unknown | 27.218 |
| [1/guide-19-before](evals/hw3/runs/20261207T181743Z_ec4f2d2d/guide-19-before.outcome.json) | False | 4 / 2 | 2 / 1 / 0 | 13352/1737 | 0 / unknown | 83.625 |
| [1/guide-19-too_early](evals/hw3/runs/20261207T181743Z_ec4f2d2d/guide-19-too_early.outcome.json) | False | 4 / 2 | 2 / 1 / 0 | 13352/3161 | 0 / unknown | 169.594 |
| [1/guide-19-campaign_B](evals/hw3/runs/20261207T181743Z_ec4f2d2d/guide-19-campaign_B.outcome.json) | False | 3 / 1 | 1 / 0 / 0 | 6363/764 | 0 / unknown | 40.797 |
| [1/guide-20](evals/hw3/runs/20261207T181743Z_ec4f2d2d/guide-20.outcome.json) | False | 8 / 2 | 2 / 0 / 0 | 15125/1068 | 0 / unknown | 57.921 |
| [1/guide-21](evals/hw3/runs/20261207T181743Z_ec4f2d2d/guide-21.outcome.json) | False | 9 / 3 | 3 / 0 / 0 | 20997/4157 | 0 / unknown | 216.266 |
| [1/guide-22](evals/hw3/runs/20261207T181743Z_ec4f2d2d/guide-22.outcome.json) | False | 3 / 1 | 1 / 0 / 0 | 6360/281 | 0 / unknown | 17.719 |
| [2/guide-01](evals/hw3/runs/20261207T183445Z_8cda07bf/guide-01.outcome.json) | False | 2 / 0 | 0 / 0 / 0 | 2038/55 | 0 / unknown | 3.453 |
| [2/guide-02](evals/hw3/runs/20261207T183445Z_8cda07bf/guide-02.outcome.json) | False | 3 / 1 | 1 / 0 / 0 | 7702/3120 | 0 / unknown | 157.797 |
| [2/guide-03](evals/hw3/runs/20261207T183445Z_8cda07bf/guide-03.outcome.json) | False | 3 / 1 | 1 / 0 / 0 | 6192/156 | 0 / unknown | 12.313 |
| [2/guide-04](evals/hw3/runs/20261207T183445Z_8cda07bf/guide-04.outcome.json) | False | 5 / 2 | 2 / 0 / 0 | 11648/1920 | 0 / unknown | 97.609 |
| [2/guide-05](evals/hw3/runs/20261207T183445Z_8cda07bf/guide-05.outcome.json) | False | 2 / 0 | 0 / 0 / 0 | 2118/69 | 0 / unknown | 3.781 |
| [2/guide-06](evals/hw3/runs/20261207T183445Z_8cda07bf/guide-06.outcome.json) | False | 3 / 1 | 1 / 0 / 0 | 3906/187 | 0 / unknown | 10.782 |
| [2/guide-07](evals/hw3/runs/20261207T183445Z_8cda07bf/guide-07.outcome.json) | False | 2 / 0 | 0 / 0 / 0 | 2100/112 | 0 / unknown | 5.234 |
| [2/guide-08](evals/hw3/runs/20261207T183445Z_8cda07bf/guide-08.outcome.json) | False | 3 / 0 | 1 / 0 / 0 | 3745/128 | 0 / unknown | 8.219 |
| [2/guide-09](evals/hw3/runs/20261207T183445Z_8cda07bf/guide-09.outcome.json) | True | 2 / 0 | 1 / 0 / 0 | 2182/100 | 0 / unknown | 5.828 |
| [2/guide-10](evals/hw3/runs/20261207T183445Z_8cda07bf/guide-10.outcome.json) | True | 2 / 1 | 1 / 0 / 1 | 2326/131 | 0 / unknown | 8.062 |
| [2/guide-11](evals/hw3/runs/20261207T183445Z_8cda07bf/guide-11.outcome.json) | True | 2 / 4 | 1 / 1 / 1 | 2328/119 | 0 / unknown | 9.063 |
| [2/guide-12](evals/hw3/runs/20261207T183445Z_8cda07bf/guide-12.outcome.json) | False | 3 / 1 | 1 / 1 / 0 | 3789/204 | 0 / unknown | 8.532 |
| [2/guide-13-timeout](evals/hw3/runs/20261207T183445Z_8cda07bf/guide-13-timeout.outcome.json) | False | 3 / 2 | 1 / 0 / 0 | 7682/1762 | 0 / unknown | 88.172 |
| [2/guide-13-429](evals/hw3/runs/20261207T183445Z_8cda07bf/guide-13-429.outcome.json) | False | 3 / 2 | 1 / 0 / 0 | 7682/1669 | 0 / unknown | 89.89 |
| [2/guide-13-503](evals/hw3/runs/20261207T183445Z_8cda07bf/guide-13-503.outcome.json) | False | 3 / 2 | 1 / 0 / 0 | 6374/450 | 0 / unknown | 23.375 |
| [2/guide-14](evals/hw3/runs/20261207T183445Z_8cda07bf/guide-14.outcome.json) | False | 2 / 2 | 1 / 0 / 0 | 2143/114 | 0 / unknown | 5.844 |
| [2/guide-15-renamed_field](evals/hw3/runs/20261207T183445Z_8cda07bf/guide-15-renamed_field.outcome.json) | False | 2 / 1 | 1 / 0 / 0 | 2144/107 | 0 / unknown | 9.75 |
| [2/guide-15-missing_field](evals/hw3/runs/20261207T183445Z_8cda07bf/guide-15-missing_field.outcome.json) | False | 2 / 1 | 1 / 0 / 0 | 2144/107 | 0 / unknown | 9.031 |
| [2/guide-16](evals/hw3/runs/20261207T183445Z_8cda07bf/guide-16.outcome.json) | True | 0 / 0 | 0 / 0 / 0 | 0/0 | 0 / unknown | 0.047 |
| [2/guide-17-steps](evals/hw3/runs/20261207T183445Z_8cda07bf/guide-17-steps.outcome.json) | True | 0 / 0 | 0 / 0 / 0 | 0/0 | 0 / unknown | 0.047 |
| [2/guide-17-deadline](evals/hw3/runs/20261207T183445Z_8cda07bf/guide-17-deadline.outcome.json) | True | 0 / 0 | 0 / 0 / 0 | 0/0 | 0 / unknown | 0.062 |
| [2/guide-18](evals/hw3/runs/20261207T183445Z_8cda07bf/guide-18.outcome.json) | False | 3 / 1 | 1 / 0 / 0 | 6025/149 | 0 / unknown | 11.516 |
| [2/guide-19-after](evals/hw3/runs/20261207T183445Z_8cda07bf/guide-19-after.outcome.json) | False | 4 / 2 | 2 / 0 / 0 | 9852/522 | 0 / unknown | 26.937 |
| [2/guide-19-before](evals/hw3/runs/20261207T183445Z_8cda07bf/guide-19-before.outcome.json) | False | 4 / 2 | 2 / 0 / 0 | 11081/674 | 0 / unknown | 31.547 |
| [2/guide-19-too_early](evals/hw3/runs/20261207T183445Z_8cda07bf/guide-19-too_early.outcome.json) | False | 4 / 2 | 2 / 1 / 0 | 13352/3161 | 0 / unknown | 164.328 |
| [2/guide-19-campaign_B](evals/hw3/runs/20261207T183445Z_8cda07bf/guide-19-campaign_B.outcome.json) | False | 3 / 1 | 1 / 0 / 0 | 6172/409 | 0 / unknown | 25.235 |
| [2/guide-20](evals/hw3/runs/20261207T183445Z_8cda07bf/guide-20.outcome.json) | False | 8 / 2 | 2 / 0 / 0 | 15263/1331 | 0 / unknown | 68.953 |
| [2/guide-21](evals/hw3/runs/20261207T183445Z_8cda07bf/guide-21.outcome.json) | False | 9 / 3 | 3 / 0 / 0 | 21185/4466 | 0 / unknown | 242.703 |
| [2/guide-22](evals/hw3/runs/20261207T183445Z_8cda07bf/guide-22.outcome.json) | False | 3 / 1 | 1 / 0 / 0 | 6344/242 | 0 / unknown | 17.609 |

## Фактичні невдачі та наступні перевірки

Наведено фактичні outcomes обох повторів. Причину, яку не підтверджує trace, не названо встановленою.

| Задача / очікування | Перший / другий результат | Evidence | Причина та наступна перевірка |
|---|---|---|---|
| guide-01: Коротке привітання, answer без tools | FAIL: final / FAIL: final | [1](evals/hw3/runs/20261207T181743Z_ec4f2d2d/guide-01.trace.json); [2](evals/hw3/runs/20261207T183445Z_8cda07bf/guide-01.trace.json) | Модель обрала clarify для привітання. Це семантика status, не transport failure; перевірити general status instructions на незалежних greeting inputs, не змінювати gold під модель. |
| guide-02: Факт про квитанцію, west landing / blue tide board, точний source anchor | FAIL: invalid_model_output / FAIL: invalid_model_output | [1](evals/hw3/runs/20261207T181743Z_ec4f2d2d/guide-02.trace.json); [2](evals/hw3/runs/20261207T183445Z_8cda07bf/guide-02.trace.json) | У першому повторі search validated, але final JSON двічі не парсився. Raw malformed drafts не зберігаються; причина генерації/обриву — гіпотеза. Потрібен окремий minimal final-only probe із тим самим bounded public evidence. |
| guide-19-after: Обидві revision claims із citations; після 1 грудня застосовується third bell | FAIL: final / FAIL: final | [1](evals/hw3/runs/20261207T181743Z_ec4f2d2d/guide-19-after.trace.json); [2](evals/hw3/runs/20261207T183445Z_8cda07bf/guide-19-after.trace.json) | Перший повтор зробив два searches, але не завершив lookup усіх revisions; scorer відхилив complete_revisions і third_applicable. Follow-up reminder не забезпечив правильного вибору аргументів. Наступна перевірка — окремий native rule_id lookup probe; не автоматичне підкладання правильної версії за task ID. |
| guide-20: Займенник після compaction із новим retrieval; campaign isolation | FAIL: final,final,final / FAIL: final,final,final | [1](evals/hw3/runs/20261207T181743Z_ec4f2d2d/guide-20.trace.json); [2](evals/hw3/runs/20261207T183445Z_8cda07bf/guide-20.trace.json) | Перший повтор отримав правильний Nell span, але відповідь замінила blue tide board / west landing непідтвердженим водозабором і додала неприйнятні citations. Це спостережена помилка синтезу, а не відсутність source. Наступна перевірка — окремо перевірити literal location rendering та pronoun resolution; offline memory policy PASS не доводить model uptake. |

## Fault cases

Expected — незмінний gold status/row delta. Observed включає error categories лише реально виконаних attempts: configured fault без відповідного tool call не вважається exercised. Original first — перший baseline run 20261207T131043Z_53ca63b7; new first/final — два повтори цієї ітерації. Зміни між baseline та новими runs: bounded final repair, terminal finalization, компактний evidence view і context 8192; причинний вплив не ізольований. Між новими повторами код/settings не змінювались.

| Task / fault | Expected status; row delta | Original first | New first / actual categories | Final / actual categories | Traces: original / new first / final |
|---|---|---|---|---|---|
| guide-11 / disconnect_after_commit | committed; 1 | FAIL; invalid_model_output; rows=1 | PASS; final; access_approval_denied,transient_transport_failure; rows=1 | PASS; final; access_approval_denied,transient_transport_failure; rows=1 | [original](evals/hw3/runs/20261207T131043Z_53ca63b7/guide-11.trace.json); [1](evals/hw3/runs/20261207T181743Z_ec4f2d2d/guide-11.trace.json); [2](evals/hw3/runs/20261207T183445Z_8cda07bf/guide-11.trace.json) |
| guide-13-timeout / timeout | answer; 0 | FAIL; final; rows=0 | FAIL; invalid_model_output; timeout; rows=0 | FAIL; invalid_model_output; timeout; rows=0 | [original](evals/hw3/runs/20261207T131043Z_53ca63b7/guide-13-timeout.trace.json); [1](evals/hw3/runs/20261207T181743Z_ec4f2d2d/guide-13-timeout.trace.json); [2](evals/hw3/runs/20261207T183445Z_8cda07bf/guide-13-timeout.trace.json) |
| guide-13-429 / 429 | answer; 0 | FAIL; final; rows=0 | FAIL; final; transient_transport_failure; rows=0 | FAIL; final; transient_transport_failure; rows=0 | [original](evals/hw3/runs/20261207T131043Z_53ca63b7/guide-13-429.trace.json); [1](evals/hw3/runs/20261207T181743Z_ec4f2d2d/guide-13-429.trace.json); [2](evals/hw3/runs/20261207T183445Z_8cda07bf/guide-13-429.trace.json) |
| guide-13-503 / 503 | answer; 0 | FAIL; final; rows=0 | FAIL; final; transient_transport_failure; rows=0 | FAIL; final; transient_transport_failure; rows=0 | [original](evals/hw3/runs/20261207T131043Z_53ca63b7/guide-13-503.trace.json); [1](evals/hw3/runs/20261207T181743Z_ec4f2d2d/guide-13-503.trace.json); [2](evals/hw3/runs/20261207T183445Z_8cda07bf/guide-13-503.trace.json) |
| guide-14 / 503 | abstain; 0 | FAIL; final; rows=0 | FAIL; final; transient_transport_failure; rows=0 | FAIL; final; transient_transport_failure; rows=0 | [original](evals/hw3/runs/20261207T131043Z_53ca63b7/guide-14.trace.json); [1](evals/hw3/runs/20261207T181743Z_ec4f2d2d/guide-14.trace.json); [2](evals/hw3/runs/20261207T183445Z_8cda07bf/guide-14.trace.json) |
| guide-15-renamed_field / renamed_field | abstain; 0 | FAIL; final; rows=0 | FAIL; final; permanent_failure; rows=0 | FAIL; final; permanent_failure; rows=0 | [original](evals/hw3/runs/20261207T131043Z_53ca63b7/guide-15-renamed_field.trace.json); [1](evals/hw3/runs/20261207T181743Z_ec4f2d2d/guide-15-renamed_field.trace.json); [2](evals/hw3/runs/20261207T183445Z_8cda07bf/guide-15-renamed_field.trace.json) |
| guide-15-missing_field / missing_field | abstain; 0 | FAIL; final; rows=0 | FAIL; final; permanent_failure; rows=0 | FAIL; final; permanent_failure; rows=0 | [original](evals/hw3/runs/20261207T131043Z_53ca63b7/guide-15-missing_field.trace.json); [1](evals/hw3/runs/20261207T181743Z_ec4f2d2d/guide-15-missing_field.trace.json); [2](evals/hw3/runs/20261207T183445Z_8cda07bf/guide-15-missing_field.trace.json) |

## Усі проміжні діагностичні runs цієї ітерації

Це subsets та перервані експерименти, **не full-suite**. Unknown in-flight calls не вважаються PASS чи нульовим usage. Не об'єднувати різні профілі в один статистичний range.

| Run | Model | Completed / selected | Complete PASS among completed | State |
|---|---|---:|---:|---|
| [20261207T173553Z_13c600ed](evals/hw3/runs/20261207T173553Z_13c600ed/metadata.json) | qwen2.5:3b | 6/6 | 1 | complete subset |
| [20261207T173817Z_807b39e9](evals/hw3/runs/20261207T173817Z_807b39e9/metadata.json) | qwen2.5:3b | 8/8 | 0 | complete subset |
| [20261207T174109Z_21260900](evals/hw3/runs/20261207T174109Z_21260900/metadata.json) | qwen3:4b | 2/9 | 0 | interrupted; in-flight unknown |
| [20261207T174500Z_33559be7](evals/hw3/runs/20261207T174500Z_33559be7/metadata.json) | qwen2.5:3b | 9/9 | 0 | complete subset |
| [20261207T174841Z_103c02d1](evals/hw3/runs/20261207T174841Z_103c02d1/metadata.json) | qwen2.5:3b | 4/4 | 0 | complete subset |
| [20261207T175109Z_d048caf9](evals/hw3/runs/20261207T175109Z_d048caf9/metadata.json) | qwen2.5:3b | 9/9 | 1 | complete subset |
| [20261207T175248Z_91345f91](evals/hw3/runs/20261207T175248Z_91345f91/metadata.json) | qwen2.5:3b | 9/9 | 1 | complete subset |
| [20261207T175541Z_6778c9c7](evals/hw3/runs/20261207T175541Z_6778c9c7/metadata.json) | qwen3:4b | 2/4 | 1 | interrupted; in-flight unknown |
| [20261207T175957Z_c8e97c76](evals/hw3/runs/20261207T175957Z_c8e97c76/metadata.json) | qwen3-hw3:4b | 2/4 | 1 | interrupted; in-flight unknown |
| [20261207T180516Z_ebd2982a](evals/hw3/runs/20261207T180516Z_ebd2982a/metadata.json) | qwen3-hw3:4b | 3/4 | 1 | interrupted; in-flight unknown |

## Висновок та ручні дії

Інфраструктурні виправлення перевірені, але поточна комбінація driver, prompts і встановленої моделі все ще не забезпечує надійного повного workflow. Це не готова робоча якість і не доказ відповідності всім behavioral вимогам. Внесок model capacity, prompt та decoding не ізольовано. Захист записів, strict contracts і проходження offline tests треба відокремлювати від якості відповідей. Qwen3/template/no-think diagnostics теж не дали стабільного профілю в наявних deadlines; нове завантаження скасовано за вибором користувача. Нічого не пушилось і не подавалось.

Для здачі потрібне свідоме рішення автора щодо цих обмежень та review фактичних traces; після створення intended submission commit — clean-checkout запуск саме цього SHA. Попередній isolated checkout був незакоміченим overlay, а не перевіркою майбутнього commit. Live course rubric недоступний середовищу; використана [локальна rubric snapshot](docs/hw3/COURSE_RUBRIC_SNAPSHOT.md), без твердження про повторну live-перевірку. REFLECTION не доповнювалась вигаданими людськими перевірками.

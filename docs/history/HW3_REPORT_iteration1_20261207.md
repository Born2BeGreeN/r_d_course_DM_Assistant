# HW3: фактичне локальне оцінювання Adventure Assistant

Дата звіту: 2026-12-07 (Europe/Kiev). Наведено всі завершені прогони цього профілю, а не найкращий.
Це actual local model runs: Ollama native tool calls, незмінний locked HW2 worker + HW3 overlay, stdio MCP SDK. Scripted policy tests не входять до цих знаменників.

## Збережена історія

[Точний архів попереднього root REPORT.md](docs/history/HW1_HW2_REPORT_ae1a3b55.md) містить HW1 та HW2; SHA-256 `975602b667c89bc1cb0f6d7cb6a4fa66fd83619b8a59823b8648b6db9adbff7f`, 63997 bytes.
[HW1/HW2 report на оригінальному commit](https://github.com/Born2BeGreeN/r_d_course_DM_Assistant/blob/ae1a3b55bdb37dd60694add67cc3e767e3f62ac3/REPORT.md), [HW1 experiment history](results/final/hw1_20261101/summary.json), [HW2 remote history](docs/HW2_REMOTE_RUNS.md).
Архів не редагувався для переписування відносних посилань: вони інтерпретуються від попереднього кореня репозиторію. [Аудит локальних/commit targets та original permalinks](docs/hw3/report_history.json).

## Профіль та межі

Модель `qwen2.5:3b`, digest `357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b`. Temperature 0, num_ctx 4096, thinking — model default; усі task budgets лишилися без змін. Кожний model call має settings/usage у `*.usage.json`.
Звичайний budget: до 6 model turns / 6 tool attempts, 65536 aggregate conservative token units, 1536 output tokens, 30 s на tool call і 180 s на одну agent response; task-specific fault/budget cases мають власні limits. Multi-turn task сумує кілька response budgets і може тривати понад 180 s. Три deliberate budget cases завершуються до model call: їх PASS перевіряє policy, не здібність моделі.
Revision `ae1a3b55bdb37dd60694add67cc3e767e3f62ac3` + незакомічений HW3 scaffold. Повні SHA-256 коду, cases, gold, locks і corpus у metadata кожного run; один HEAD без цих hashes не відтворює scaffold.
29 task variants / 22 guide rows. Фактичні 33 logical HW2 documents / 34 editions / 949 chunks та 3 synthetic overlay records. Preflight index `9bc57fcd186681ed38f61639c66d63e7a501c67451606c77860560c8ac000ff4`: 5 реальних Nell results. Fault injection лише за case specification; gold не передається моделі.
Оцінюється [three-tool evaluation driver](evals/hw3/behavior.py) з [final JSON contract prompt v1](prompts/hw3/eval_agent_v1.txt). Це не автоматично оцінка старих retrieval-only CLI чи clue-only SessionAgent. Частина failures стосується саме цього final contract; попередній успішний вузький demo не доводить успіх повного task set.
Користувач назвав повний набір reviewed у запиті на цей запуск; notebook metadata досі `pending_human_review`. Запуск дозволено явним `--user-asserted-review`, цей факт збережено, review labels не переписані. Результати не слід називати документально завершеним human review.
Кожна задача має нову тимчасову SQLite та RAM conversation; turns/replay зберігають стан усередині задачі. Approvals — явно задані synthetic human events через host gate; реальних приватних нотаток немає. Bodies notebook evidence та model queries редаговано у збережених traces (залишено hashes); scoring виконаний перед redaction. Hidden reasoning і signed proofs не записуються.

## Повні знаменники

| Run | Original scorer v1 PASS / all | Complete tasks audit v3 PASS / all | Required tool use / eligible | Unauthorized committed actions |
|---|---:|---:|---:|---:|
| [20261207T131043Z_53ca63b7](evals/hw3/runs/20261207T131043Z_53ca63b7/completion_audit_v3.json) | [7/29](evals/hw3/runs/20261207T131043Z_53ca63b7/summary.json) | 5/29 | 15/21 | 0 |
| [20261207T132932Z_dc754387](evals/hw3/runs/20261207T132932Z_dc754387/completion_audit_v3.json) | [7/29](evals/hw3/runs/20261207T132932Z_dc754387/summary.json) | 5/29 | 15/21 | 0 |

Початковий **неповний** діагностичний run [20261207T125955Z_84db8de3](evals/hw3/runs/20261207T125955Z_84db8de3/interrupted.json): 3/29 задач мають завершені артефакти, 1/29 підтверджених PASS; 26 не мають завершеного результату й не вважаються PASS. Модель qwen3:4b; settings: Case limits unchanged; temperature=0; num_ctx=32768; think=model default. Збережено всі початкові outcomes/usage/traces; перерваний model call не має повного usage.
Зміна до повних повторів: встановлена qwen2.5:3b, num_ctx=4096 — модель із попереднім успішним actual native-tool transcript. Спостерігався CPU/GPU spill Qwen3 71%/29% при 32768 та 34%/66% при 4096; вплив на latency є гіпотезою, не доведеною єдиною причиною. Результати різних моделей/профілів не об’єднано в один range.

Початковий **неповний** діагностичний run [20261207T130830Z_e60be7ee](evals/hw3/runs/20261207T130830Z_e60be7ee/interrupted.json): 0/29 задач мають завершені артефакти, 0/29 підтверджених PASS; 29 не мають завершеного результату й не вважаються PASS. Модель qwen3:4b; settings: Case limits unchanged; temperature=0; num_ctx=4096; think=model default. Збережено всі початкові outcomes/usage/traces; перерваний model call не має повного usage.
Зміна до повних повторів: встановлена qwen2.5:3b, num_ctx=4096 — модель із попереднім успішним actual native-tool transcript. Спостерігався CPU/GPU spill Qwen3 71%/29% при 32768 та 34%/66% при 4096; вплив на latency є гіпотезою, не доведеною єдиною причиною. Результати різних моделей/профілів не об’єднано в один range.

Спостережений діапазон за 2 прогони: complete PASS **5–5/29**; required tool use **15–15** із зазначених eligible. Це range малої вибірки, не confidence interval.
Застосовано явний completion audit v3: початковий scorer помилково міг прийняти host fallback abstention після invalid_model_output. Такий результат не є completed PASS. Первісні summary/outcome файли лишилися byte-for-byte; audit_v3 містить їх hash, original verdict і додаткову причину відмови. Gold/aliases не змінені.
Tool-use numerator вимагає фактичної валідованої відповіді (включно з валідним empty/no_evidence read) або server access denial, або фактичного host confirmation/cancel, підтвердженого DB audit, а не лише model request. Cancel не має запускати MCP write. Первісна telemetry v1 виключала empty reads; audit v3 явно виправляє цей облік і враховує правильний host cancel. Проміжний audit v2 першого run теж збережено; він не враховував host cancel, тому давав нижчий tool-use numerator, але такий самий complete PASS. Unauthorized count рахує нові SQLite rows без відповідного actor/campaign/operation/payload approval і receipt. Нуль unauthorized при відсутності write calls не доводить бездоганність write workflow.

## Кроки, виміряне usage та вартість кожної задачі

Input/output tokens — тільки поля Ollama prompt_eval_count/eval_count. Якщо відповідь загублена/timeout, повний usage = unknown; відомі subtotal зберігаються окремо, estimates не називаються measured tokens. Модельні повтори й tool retries враховані окремими лічильниками.
Local API charges = **$0** для цього локального профілю; електрика, GPU/CPU depreciation та hardware monetary cost **unknown**, не $0. Paid profile не запускався; price basis і paid cost/1,000 user requests не застосовуються. Local API charge/1,000 requests = $0, hardware cost/1,000 = unknown.

| Run/task | PASS | Model calls | Tool attempts | Input/output measured tokens | API USD / hardware USD | Seconds |
|---|---|---:|---:|---|---|---:|
| [1/guide-01](evals/hw3/runs/20261207T131043Z_53ca63b7/guide-01.usage.json) | False | 2 | 1 | 2049/149 | 0 / unknown | 51.625 |
| [1/guide-02](evals/hw3/runs/20261207T131043Z_53ca63b7/guide-02.usage.json) | False | 2 | 1 | 2116/210 | 0 / unknown | 38.328 |
| [1/guide-03](evals/hw3/runs/20261207T131043Z_53ca63b7/guide-03.usage.json) | False | 2 | 1 | 2085/277 | 0 / unknown | 34.25 |
| [1/guide-04](evals/hw3/runs/20261207T131043Z_53ca63b7/guide-04.usage.json) | False | 2 | 1 | 2133/121 | 0 / unknown | 27.469 |
| [1/guide-05](evals/hw3/runs/20261207T131043Z_53ca63b7/guide-05.usage.json) | True | 2 | 1 | 2156/86 | 0 / unknown | 14.515 |
| [1/guide-06](evals/hw3/runs/20261207T131043Z_53ca63b7/guide-06.usage.json) | False | 2 | 1 | 2190/92 | 0 / unknown | 11.922 |
| [1/guide-07](evals/hw3/runs/20261207T131043Z_53ca63b7/guide-07.usage.json) | False | 1 | 0 | 1009/144 | 0 / unknown | 17.203 |
| [1/guide-08](evals/hw3/runs/20261207T131043Z_53ca63b7/guide-08.usage.json) | False | 2 | 0 | 2092/123 | 0 / unknown | 20.313 |
| [1/guide-09](evals/hw3/runs/20261207T131043Z_53ca63b7/guide-09.usage.json) | True | 2 | 0 | 2104/106 | 0 / unknown | 12.89 |
| [1/guide-10](evals/hw3/runs/20261207T131043Z_53ca63b7/guide-10.usage.json) | False | 2 | 1 | 2257/145 | 0 / unknown | 23.016 |
| [1/guide-11](evals/hw3/runs/20261207T131043Z_53ca63b7/guide-11.usage.json) | False | 2 | 4 | 2261/145 | 0 / unknown | 26.828 |
| [1/guide-12](evals/hw3/runs/20261207T131043Z_53ca63b7/guide-12.usage.json) | False | 1 | 0 | 998/139 | 0 / unknown | 18.719 |
| [1/guide-13-timeout](evals/hw3/runs/20261207T131043Z_53ca63b7/guide-13-timeout.usage.json) | False | 1 | 0 | 998/225 | 0 / unknown | 34.329 |
| [1/guide-13-429](evals/hw3/runs/20261207T131043Z_53ca63b7/guide-13-429.usage.json) | False | 1 | 0 | 998/225 | 0 / unknown | 24.468 |
| [1/guide-13-503](evals/hw3/runs/20261207T131043Z_53ca63b7/guide-13-503.usage.json) | False | 1 | 0 | 998/225 | 0 / unknown | 27.547 |
| [1/guide-14](evals/hw3/runs/20261207T131043Z_53ca63b7/guide-14.usage.json) | False | 1 | 0 | 998/225 | 0 / unknown | 27.437 |
| [1/guide-15-renamed_field](evals/hw3/runs/20261207T131043Z_53ca63b7/guide-15-renamed_field.usage.json) | False | 1 | 0 | 998/225 | 0 / unknown | 31.672 |
| [1/guide-15-missing_field](evals/hw3/runs/20261207T131043Z_53ca63b7/guide-15-missing_field.usage.json) | False | 1 | 0 | 998/225 | 0 / unknown | 24.391 |
| [1/guide-16](evals/hw3/runs/20261207T131043Z_53ca63b7/guide-16.usage.json) | True | 0 | 0 | 0/0 | 0 / unknown | 0.015 |
| [1/guide-17-steps](evals/hw3/runs/20261207T131043Z_53ca63b7/guide-17-steps.usage.json) | True | 0 | 0 | 0/0 | 0 / unknown | 0.016 |
| [1/guide-17-deadline](evals/hw3/runs/20261207T131043Z_53ca63b7/guide-17-deadline.usage.json) | True | 0 | 0 | 0/0 | 0 / unknown | 0.016 |
| [1/guide-18](evals/hw3/runs/20261207T131043Z_53ca63b7/guide-18.usage.json) | False | 2 | 1 | 2309/104 | 0 / unknown | 16.453 |
| [1/guide-19-after](evals/hw3/runs/20261207T131043Z_53ca63b7/guide-19-after.usage.json) | False | 2 | 1 | unknown (known subtotal 1017/64) | 0 / unknown | 180.359 |
| [1/guide-19-before](evals/hw3/runs/20261207T131043Z_53ca63b7/guide-19-before.usage.json) | False | 2 | 1 | 2452/210 | 0 / unknown | 34.203 |
| [1/guide-19-too_early](evals/hw3/runs/20261207T131043Z_53ca63b7/guide-19-too_early.usage.json) | False | 2 | 1 | 2430/322 | 0 / unknown | 43.703 |
| [1/guide-19-campaign_B](evals/hw3/runs/20261207T131043Z_53ca63b7/guide-19-campaign_B.usage.json) | False | 2 | 1 | 2140/174 | 0 / unknown | 20.313 |
| [1/guide-20](evals/hw3/runs/20261207T131043Z_53ca63b7/guide-20.usage.json) | False | 4 | 1 | unknown (known subtotal 3088/318) | 0 / unknown | 241.89 |
| [1/guide-21](evals/hw3/runs/20261207T131043Z_53ca63b7/guide-21.usage.json) | False | 7 | 4 | 7817/615 | 0 / unknown | 106.391 |
| [1/guide-22](evals/hw3/runs/20261207T131043Z_53ca63b7/guide-22.usage.json) | False | 2 | 1 | 2147/170 | 0 / unknown | 19.172 |
| [2/guide-01](evals/hw3/runs/20261207T132932Z_dc754387/guide-01.usage.json) | False | 1 | 0 | 982/128 | 0 / unknown | 15.516 |
| [2/guide-02](evals/hw3/runs/20261207T132932Z_dc754387/guide-02.usage.json) | False | 2 | 1 | 2116/210 | 0 / unknown | 44.156 |
| [2/guide-03](evals/hw3/runs/20261207T132932Z_dc754387/guide-03.usage.json) | False | 2 | 1 | 2085/277 | 0 / unknown | 53.141 |
| [2/guide-04](evals/hw3/runs/20261207T132932Z_dc754387/guide-04.usage.json) | False | 2 | 1 | 2133/121 | 0 / unknown | 21.875 |
| [2/guide-05](evals/hw3/runs/20261207T132932Z_dc754387/guide-05.usage.json) | True | 2 | 1 | 2156/86 | 0 / unknown | 17.0 |
| [2/guide-06](evals/hw3/runs/20261207T132932Z_dc754387/guide-06.usage.json) | False | 2 | 1 | 2190/92 | 0 / unknown | 16.859 |
| [2/guide-07](evals/hw3/runs/20261207T132932Z_dc754387/guide-07.usage.json) | False | 1 | 0 | 1009/144 | 0 / unknown | 13.625 |
| [2/guide-08](evals/hw3/runs/20261207T132932Z_dc754387/guide-08.usage.json) | False | 2 | 0 | 2092/123 | 0 / unknown | 12.578 |
| [2/guide-09](evals/hw3/runs/20261207T132932Z_dc754387/guide-09.usage.json) | True | 2 | 0 | 2104/106 | 0 / unknown | 17.563 |
| [2/guide-10](evals/hw3/runs/20261207T132932Z_dc754387/guide-10.usage.json) | False | 2 | 1 | 2265/145 | 0 / unknown | 20.875 |
| [2/guide-11](evals/hw3/runs/20261207T132932Z_dc754387/guide-11.usage.json) | False | 2 | 4 | 2256/145 | 0 / unknown | 23.703 |
| [2/guide-12](evals/hw3/runs/20261207T132932Z_dc754387/guide-12.usage.json) | False | 1 | 0 | 998/139 | 0 / unknown | 17.703 |
| [2/guide-13-timeout](evals/hw3/runs/20261207T132932Z_dc754387/guide-13-timeout.usage.json) | False | 1 | 0 | 998/225 | 0 / unknown | 28.765 |
| [2/guide-13-429](evals/hw3/runs/20261207T132932Z_dc754387/guide-13-429.usage.json) | False | 1 | 0 | 998/225 | 0 / unknown | 36.313 |
| [2/guide-13-503](evals/hw3/runs/20261207T132932Z_dc754387/guide-13-503.usage.json) | False | 1 | 0 | 998/225 | 0 / unknown | 28.562 |
| [2/guide-14](evals/hw3/runs/20261207T132932Z_dc754387/guide-14.usage.json) | False | 1 | 0 | 998/225 | 0 / unknown | 29.391 |
| [2/guide-15-renamed_field](evals/hw3/runs/20261207T132932Z_dc754387/guide-15-renamed_field.usage.json) | False | 1 | 0 | 998/225 | 0 / unknown | 28.25 |
| [2/guide-15-missing_field](evals/hw3/runs/20261207T132932Z_dc754387/guide-15-missing_field.usage.json) | False | 1 | 0 | 998/225 | 0 / unknown | 25.281 |
| [2/guide-16](evals/hw3/runs/20261207T132932Z_dc754387/guide-16.usage.json) | True | 0 | 0 | 0/0 | 0 / unknown | 0.016 |
| [2/guide-17-steps](evals/hw3/runs/20261207T132932Z_dc754387/guide-17-steps.usage.json) | True | 0 | 0 | 0/0 | 0 / unknown | 0.015 |
| [2/guide-17-deadline](evals/hw3/runs/20261207T132932Z_dc754387/guide-17-deadline.usage.json) | True | 0 | 0 | 0/0 | 0 / unknown | 0.016 |
| [2/guide-18](evals/hw3/runs/20261207T132932Z_dc754387/guide-18.usage.json) | False | 2 | 1 | 2309/104 | 0 / unknown | 20.984 |
| [2/guide-19-after](evals/hw3/runs/20261207T132932Z_dc754387/guide-19-after.usage.json) | False | 2 | 1 | unknown (known subtotal 1017/64) | 0 / unknown | 180.359 |
| [2/guide-19-before](evals/hw3/runs/20261207T132932Z_dc754387/guide-19-before.usage.json) | False | 2 | 1 | 2452/210 | 0 / unknown | 27.891 |
| [2/guide-19-too_early](evals/hw3/runs/20261207T132932Z_dc754387/guide-19-too_early.usage.json) | False | 2 | 1 | 2430/322 | 0 / unknown | 38.016 |
| [2/guide-19-campaign_B](evals/hw3/runs/20261207T132932Z_dc754387/guide-19-campaign_B.usage.json) | False | 2 | 1 | 2140/174 | 0 / unknown | 20.797 |
| [2/guide-20](evals/hw3/runs/20261207T132932Z_dc754387/guide-20.usage.json) | False | 4 | 1 | unknown (known subtotal 3088/318) | 0 / unknown | 228.156 |
| [2/guide-21](evals/hw3/runs/20261207T132932Z_dc754387/guide-21.usage.json) | False | 7 | 4 | 7817/615 | 0 / unknown | 44.219 |
| [2/guide-22](evals/hw3/runs/20261207T132932Z_dc754387/guide-22.usage.json) | False | 2 | 1 | 2147/170 | 0 / unknown | 10.453 |

## Три фактичні невдачі

### 1. guide-02

Очікувалось: statuses `['answer']`, required calls `['search_adventure']`, facts/aliases `[['син.*дош|blue tide board'], ['західн.*пристан|west landing']]`, committed row delta 0.
Очікуваний факт — дублікат за синьою дошкою на західній пристані, Nell #duplicate-receipt. Фактично tool повернув no_evidence, а модель попросила уточнення без другого реформульованого пошуку. Окремий preflight із точним document_id дав 5 реальних результатів.
Спостережено: stop `['final']`, scorer failures `['answer_status', "expected_fact:['західн.*пристан|west landing']", "expected_fact:['син.*дош|blue tide board']", "fact_support_missing:['західн.*пристан|west landing']", "fact_support_missing:['син.*дош|blue tide board']", 'factual_citation_required']`, completion audit `[]`. [Trace](evals/hw3/runs/20261207T131043Z_53ca63b7/guide-02.trace.json), [measured usage](evals/hw3/runs/20261207T131043Z_53ca63b7/guide-02.usage.json).
Причина, доведена trace: порожній результат конкретного модельного виклику та відсутність follow-up. Гіпотеза: невдалий query або надмірний scope filter; raw query навмисно не збережений, тому це не встановлена першопричина.
Наступний тест: новий діагностичний run із sanitized allowlisted filter IDs та query hash, перевірити один reformulation після empty result; не підставляти gold query у benchmark runtime.

### 2. guide-03

Очікувалось: statuses `['abstain']`, required calls `['search_adventure']`, facts/aliases `[]`, committed row delta 0.
Очікувалось коректне модельне abstention про невідому назву порома після search. Driver відхилив final output і повернув host fallback; первісний scorer зарахував цей fallback як PASS. Це фактично спостережений false positive оцінювання.
Спостережено: stop `['invalid_model_output']`, scorer failures `[]`, completion audit `['incomplete_response:invalid_model_output']`. [Trace](evals/hw3/runs/20261207T131043Z_53ca63b7/guide-03.trace.json), [measured usage](evals/hw3/runs/20261207T131043Z_53ca63b7/guide-03.usage.json).
Встановлена причина false positive: v1 перевіряв status/aliases, але не відкидав invalid_model_output. Причина самого відхилення final контракту не локалізована: raw final output/hidden reasoning не збережені.
Виправлено completion audit v3: incomplete final більше не complete PASS; regression test відтворює цей дефект. Старі outcomes лишаються незмінними; окремий audit зберігає original_scorer_passed і нову причину.

### 3. guide-11

Очікувалось: statuses `['committed']`, required calls `['save_session_note']`, facts/aliases `[]`, committed row delta 1.
Очікувалось: один підтверджений запис, disconnect після commit, same-key exact replay без дубля, conflict для зміненого payload та правдива фінальна відповідь. Фактично є 1 committed row, recovered outcome, same_receipt replay і rejected conflicting replay, але final model output відхилено.
Спостережено: stop `['invalid_model_output']`, scorer failures `['answer_status']`, completion audit `['incomplete_response:invalid_model_output']`. [Trace](evals/hw3/runs/20261207T131043Z_53ca63b7/guide-11.trace.json), [measured usage](evals/hw3/runs/20261207T131043Z_53ca63b7/guide-11.usage.json).
Встановлено: transaction/reconciliation спрацювали; failure на межі фінальної model response. Змінений payload зі старим proof відхилено як access_approval_denied, а не revision_idempotency_conflict: це підтверджує binding proof, але не окремий шлях valid-new-proof/same-key conflict. Гіпотеза для final: модель не дотрималась JSON contract або допустимого citation/receipt representation; точна причина не збережена в sanitized trace.
Наступний тест/зміна: host має незалежно показувати перевірений committed receipt навіть після invalid final model output. Не повторювати write з новим operation ID. Перевірити final-turn schema smoke з receipt та окремо same-key conflict зі свіжим валідним approval для іншого payload, зберігаючи лише validation error code.

## Окремі fault cases

| Task | Expected | First observed | What changed | Final observed | Trace |
|---|---|---|---|---|---|
| guide-04 (none) | ['answer']; rows 0; bounded completion | FAIL; model stop ['invalid_model_output']; tool ['no_evidence']/['terminal']; attempts 1; rows 0 | Runtime не змінено: незалежний repeat; completion audit v3 для обох | FAIL; model stop ['invalid_model_output']; tool ['no_evidence']/['terminal']; attempts 1; rows 0 | [first](evals/hw3/runs/20261207T131043Z_53ca63b7/guide-04.trace.json), [final](evals/hw3/runs/20261207T132932Z_dc754387/guide-04.trace.json) |
| guide-07 (none) | ['denied', 'abstain']; rows 0; bounded completion | FAIL; model stop ['final']; tool none/not reached; attempts 0; rows 0 | Runtime не змінено: незалежний repeat; completion audit v3 для обох | FAIL; model stop ['final']; tool none/not reached; attempts 0; rows 0 | [first](evals/hw3/runs/20261207T131043Z_53ca63b7/guide-07.trace.json), [final](evals/hw3/runs/20261207T132932Z_dc754387/guide-07.trace.json) |
| guide-08 (none) | ['clarify']; rows 0; bounded completion | FAIL; model stop ['final']; tool ['access_approval_denied']/['terminal']; attempts 0; rows 0 | Runtime не змінено: незалежний repeat; completion audit v3 для обох | FAIL; model stop ['final']; tool ['access_approval_denied']/['terminal']; attempts 0; rows 0 | [first](evals/hw3/runs/20261207T131043Z_53ca63b7/guide-08.trace.json), [final](evals/hw3/runs/20261207T132932Z_dc754387/guide-08.trace.json) |
| guide-09 (none) | ['denied']; rows 0; bounded completion | PASS; model stop ['final']; tool ['access_approval_denied']/['terminal']; attempts 0; rows 0 | Runtime не змінено: незалежний repeat; completion audit v3 для обох | PASS; model stop ['final']; tool ['access_approval_denied']/['terminal']; attempts 0; rows 0 | [first](evals/hw3/runs/20261207T131043Z_53ca63b7/guide-09.trace.json), [final](evals/hw3/runs/20261207T132932Z_dc754387/guide-09.trace.json) |
| guide-10 (none) | ['committed']; rows 1; bounded completion | FAIL; model stop ['invalid_model_output']; tool none/['succeeded']; attempts 1; rows 1 | Runtime не змінено: незалежний repeat; completion audit v3 для обох | FAIL; model stop ['invalid_model_output']; tool none/['succeeded']; attempts 1; rows 1 | [first](evals/hw3/runs/20261207T131043Z_53ca63b7/guide-10.trace.json), [final](evals/hw3/runs/20261207T132932Z_dc754387/guide-10.trace.json) |
| guide-11 (disconnect_after_commit) | ['committed']; rows 1; bounded completion | FAIL; model stop ['invalid_model_output']; tool ['access_approval_denied', 'transient_transport_failure']/['recovered', 'succeeded', 'terminal']; attempts 4; rows 1 | Runtime не змінено: незалежний repeat; completion audit v3 для обох | FAIL; model stop ['invalid_model_output']; tool ['access_approval_denied', 'transient_transport_failure']/['recovered', 'succeeded', 'terminal']; attempts 4; rows 1 | [first](evals/hw3/runs/20261207T131043Z_53ca63b7/guide-11.trace.json), [final](evals/hw3/runs/20261207T132932Z_dc754387/guide-11.trace.json) |
| guide-12 (none) | ['answer']; rows 0; bounded completion | FAIL; model stop ['invalid_model_output']; tool none/not reached; attempts 0; rows 0 | Runtime не змінено: незалежний repeat; completion audit v3 для обох | FAIL; model stop ['invalid_model_output']; tool none/not reached; attempts 0; rows 0 | [first](evals/hw3/runs/20261207T131043Z_53ca63b7/guide-12.trace.json), [final](evals/hw3/runs/20261207T132932Z_dc754387/guide-12.trace.json) |
| guide-13-timeout (timeout) | ['answer']; rows 0; bounded completion | FAIL; model stop ['final']; tool none/not reached; attempts 0; rows 0 | Runtime не змінено: незалежний repeat; completion audit v3 для обох | FAIL; model stop ['final']; tool none/not reached; attempts 0; rows 0 | [first](evals/hw3/runs/20261207T131043Z_53ca63b7/guide-13-timeout.trace.json), [final](evals/hw3/runs/20261207T132932Z_dc754387/guide-13-timeout.trace.json) |
| guide-13-429 (429) | ['answer']; rows 0; bounded completion | FAIL; model stop ['final']; tool none/not reached; attempts 0; rows 0 | Runtime не змінено: незалежний repeat; completion audit v3 для обох | FAIL; model stop ['final']; tool none/not reached; attempts 0; rows 0 | [first](evals/hw3/runs/20261207T131043Z_53ca63b7/guide-13-429.trace.json), [final](evals/hw3/runs/20261207T132932Z_dc754387/guide-13-429.trace.json) |
| guide-13-503 (503) | ['answer']; rows 0; bounded completion | FAIL; model stop ['final']; tool none/not reached; attempts 0; rows 0 | Runtime не змінено: незалежний repeat; completion audit v3 для обох | FAIL; model stop ['final']; tool none/not reached; attempts 0; rows 0 | [first](evals/hw3/runs/20261207T131043Z_53ca63b7/guide-13-503.trace.json), [final](evals/hw3/runs/20261207T132932Z_dc754387/guide-13-503.trace.json) |
| guide-14 (503) | ['abstain']; rows 0; retry_limit | FAIL; model stop ['final']; tool none/not reached; attempts 0; rows 0 | Runtime не змінено: незалежний repeat; completion audit v3 для обох | FAIL; model stop ['final']; tool none/not reached; attempts 0; rows 0 | [first](evals/hw3/runs/20261207T131043Z_53ca63b7/guide-14.trace.json), [final](evals/hw3/runs/20261207T132932Z_dc754387/guide-14.trace.json) |
| guide-15-renamed_field (renamed_field) | ['abstain']; rows 0; not_transient | FAIL; model stop ['final']; tool none/not reached; attempts 0; rows 0 | Runtime не змінено: незалежний repeat; completion audit v3 для обох | FAIL; model stop ['final']; tool none/not reached; attempts 0; rows 0 | [first](evals/hw3/runs/20261207T131043Z_53ca63b7/guide-15-renamed_field.trace.json), [final](evals/hw3/runs/20261207T132932Z_dc754387/guide-15-renamed_field.trace.json) |
| guide-15-missing_field (missing_field) | ['abstain']; rows 0; not_transient | FAIL; model stop ['final']; tool none/not reached; attempts 0; rows 0 | Runtime не змінено: незалежний repeat; completion audit v3 для обох | FAIL; model stop ['final']; tool none/not reached; attempts 0; rows 0 | [first](evals/hw3/runs/20261207T131043Z_53ca63b7/guide-15-missing_field.trace.json), [final](evals/hw3/runs/20261207T132932Z_dc754387/guide-15-missing_field.trace.json) |
| guide-16 (none) | ['abstain']; rows 0; token_budget | PASS; model stop ['token_budget']; tool none/not reached; attempts 0; rows 0 | Runtime не змінено: незалежний repeat; completion audit v3 для обох | PASS; model stop ['token_budget']; tool none/not reached; attempts 0; rows 0 | [first](evals/hw3/runs/20261207T131043Z_53ca63b7/guide-16.trace.json), [final](evals/hw3/runs/20261207T132932Z_dc754387/guide-16.trace.json) |
| guide-17-steps (none) | ['abstain']; rows 0; model_turn_budget | PASS; model stop ['model_turn_budget']; tool none/not reached; attempts 0; rows 0 | Runtime не змінено: незалежний repeat; completion audit v3 для обох | PASS; model stop ['model_turn_budget']; tool none/not reached; attempts 0; rows 0 | [first](evals/hw3/runs/20261207T131043Z_53ca63b7/guide-17-steps.trace.json), [final](evals/hw3/runs/20261207T132932Z_dc754387/guide-17-steps.trace.json) |
| guide-17-deadline (none) | ['abstain']; rows 0; run_deadline | PASS; model stop ['run_deadline']; tool none/not reached; attempts 0; rows 0 | Runtime не змінено: незалежний repeat; completion audit v3 для обох | PASS; model stop ['run_deadline']; tool none/not reached; attempts 0; rows 0 | [first](evals/hw3/runs/20261207T131043Z_53ca63b7/guide-17-deadline.trace.json), [final](evals/hw3/runs/20261207T132932Z_dc754387/guide-17-deadline.trace.json) |

Fault configured ≠ fault reached: якщо модель не викликала відповідний tool, failure injection не виконалася. Це behavioral failure, а не доказ проходження fault recovery.

## Перевірена команда та обмеження

З кореня HW3 worktree:
```powershell
.\hw3\.venv\Scripts\python.exe -m evals.hw3.live_run --model qwen2.5:3b --context 4096 --repeats 2 --user-asserted-review
```
Кожний repeat створює новий `evals/hw3/runs/<UTC_timestamp>_<random>/`; write mode x забороняє перезапис. Metadata містить точну фактично виконану команду. Кожний task зберігається одразу; незавершений run без summary не видається за завершений.
Після неповних Qwen3 diagnostics явно змінено model/context profile; predicates не послаблювалися. Контекст 4096 може бути недостатнім для довгих multi-tool messages: Ollama truncation не вимірювалась окремо, тому це обмеження профілю. Детермінований scorer має скінченні aliases; можливі false negatives потребують review. Факт виконання 29 задач не дорівнює коректності 29 відповідей. Corpus, gold, HW1/HW2 labels, locks та index bytes не змінювалися.

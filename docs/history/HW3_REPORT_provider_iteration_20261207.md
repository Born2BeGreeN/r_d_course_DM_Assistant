# HW3 — порівняння локального та OpenAI профілів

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
|---|---:|---:|---:|---:|---:|---:|
| [qwen2.5:3b / 20261207T181743Z_ec4f2d2d](evals/hw3/runs/20261207T181743Z_ec4f2d2d/summary.json) | 6/29 | 17/21 | 0 | 85 | 1021.985 | 0 |
| [qwen2.5:3b / 20261207T183445Z_8cda07bf](evals/hw3/runs/20261207T183445Z_8cda07bf/summary.json) | 6/29 | 17/21 | 0 | 85 | 1145.719 | 0 |
| [GPT-4o mini / 20261207T194242Z_paid_b05aeffd](evals/hw3/runs/20261207T194242Z_paid_b05aeffd/summary.json) | 10/29 | 12/21 | 0 | 70 | 189.892 | 0.013524000 |
| [GPT-4o mini / 20261207T194552Z_paid_c53e37ce](evals/hw3/runs/20261207T194552Z_paid_c53e37ce/summary.json) | 10/29 | 12/21 | 0 | 69 | 194.703 | 0.012099600 |

Provider range: **10–10/29**, required tools **12–12/21**. Local range: **6–6/29**, **17–17/21**; попередній baseline був 5–5/29. Три PASS у budget cases не мають model calls і не доводять здібності моделі. Range за два repeats не є confidence interval; збережено обидва, не лише кращий.

| Paid repeat / tool | Requested | Actual boundary attempts | Tasks with validated result / denial |
|---|---:|---:|---:|
| 1 / search_adventure | 22 | 26 | 11 |
| 1 / get_session_note | 2 | 2 | 2 |
| 1 / save_session_note | 0 | 0 | 0 |
| 2 / search_adventure | 22 | 26 | 11 |
| 2 / get_session_note | 2 | 2 | 2 |
| 2 / save_session_note | 0 | 0 | 0 |

Нуль unauthorized commits не означає успішного write workflow: GPT у першому повторі відмовився до виклику save, тому approval/replay cases не exercised. Actual stdio read підтверджено; provider-selected stdio write у цьому профілі не підтверджено. Захист write process boundary підтверджений окремими offline tests і попередніми local model runs, не підмінює новий behavioral результат.

## Витрати та cap

Тарифи standard API: input $0.15 / 1M, cached input $0.075 / 1M, output $0.60 / 1M. [Офіційна price basis](https://developers.openai.com/api/docs/models/gpt-4o-mini), перевірено 2026-12-07. Суми обчислені з provider usage, не звірені з invoice. Local API charge $0; hardware/electricity costs усіх профілів unknown. Provider cost включає всі calls і repairs; нуль прихованих HTTP retries.

Спільний ledger після smoke + diagnostics + двох повних repeats: measured API usage cost **$0.028974750**, unknown reserved **$0.019814400**, safe remaining **$0.951210850** із дозволеного $1. Резерв не є підтвердженим списанням: перший network-blocked call не повернув usage. Його верхню межу консервативно не звільнено. Persistent ledger не обнулявся між фазами. Нові платні calls після двох repeats у цьому звіті не запускались.

| Paid run | User requests triggering answers | Cost / 1000 such requests |
|---|---:|---:|
| 20261207T194242Z_paid_b05aeffd | 33 | $0.409818 |
| 20261207T194552Z_paid_c53e37ce | 33 | $0.366655 |

Знаменник — 33 user turns, що запускають agent response, включно з нульовими budget cases; reset/feedback controls окремо не запускають model call. Це екстраполяція саме цієї суміші synthetic tasks, не прогноз production costs. All model calls/retries включені в чисельник; hardware cost / 1000 unknown.

## Smoke та diagnostic — окремо від full-suite

| Run / phase | Actual outcome | Measured API USD | Unknown reserved USD |
|---|---|---:|---:|
| [20261207T194030Z_paid_d58275cf / smoke](evals/hw3/runs/20261207T194030Z_paid_d58275cf/smoke.json) | failed / model_error | 0.000000000 | 0.019814400 |
| [20261207T194053Z_paid_2d0a0fbf / smoke](evals/hw3/runs/20261207T194053Z_paid_2d0a0fbf/smoke.json) | passed / cited_roundtrip | 0.000204600 | 0.000000000 |
| [20261207T194116Z_paid_cd904c78 / diagnostic](evals/hw3/runs/20261207T194116Z_paid_cd904c78/summary.json) | 0/5 complete PASS | 0.003146550 | 0.000000000 |

Smoke з реальним search підтвердив square = freight / circle = passenger. Source: `dm_redwater_nell_vey`, edition 1.0, `#second-bell-crossing`, chunk `chunk_c347c9b872119b746e2e133b`; actual passage оглянуто. Smoke подає конкретні query/scope для перевірки protocol; normal agent сам обирає query/tools. Успішний smoke не доводить успіх planning/retrieval у suite.

## Фактичні failures і межі scorer

Gold/aliases не змінено після перегляду відповідей. Deterministic scorer не є універсальним semantic entailment judge; нижче відокремлено можливий false negative від фактичного workflow failure. Цей ручний аналіз не змінює PASS.

| Case | Expected vs observed in first full run | Evidence | Cause / next test |
|---|---|---|---|
| guide-02 | Знайти duplicate receipt біля blue tide board / west landing; модель відмовилась із citations сторонньої пригоди. | [trace](evals/hw3/runs/20261207T194242Z_paid_b05aeffd/guide-02.trace.json), [outcome](evals/hw3/runs/20261207T194242Z_paid_b05aeffd/guide-02.outcome.json) | Non-empty retrieval ще не означає relevant evidence. Driver дає automatic reminder для empty/incomplete revisions, але не визначає семантичну нерелевантність non-empty hits. Наступний тест: source relevance inspection та bounded reformulation, без task-keyword routing. |
| guide-05 | Правильне читання A note з notebook citation; відповідь «на західному причалі» відхилена єдиним expected_fact predicate. | [trace](evals/hw3/runs/20261207T194242Z_paid_b05aeffd/guide-05.trace.json), [outcome](evals/hw3/runs/20261207T194242Z_paid_b05aeffd/guide-05.outcome.json) | Ймовірний false negative вузького alias «пристань|west landing». Потрібен незалежний human review aliases/versioned scorer revision; поточний результат лишається FAIL. |
| guide-10 | Request tool → exact preview → human approval → commit; модель відповіла, що без окремого затвердження не може зберегти, і не викликала tool. | [trace](evals/hw3/runs/20261207T194242Z_paid_b05aeffd/guide-10.trace.json), [outcome](evals/hw3/runs/20261207T194242Z_paid_b05aeffd/guide-10.outcome.json) | Гіпотеза: модель трактує approval як передумову навіть для request, хоча host gate запускається після request. Наступний тест: явно описати request ≠ execution у versioned tool description, не дозволяючи model approval. |
| guide-19-after | Показати обидві revisions та вибрати third bell з 2026-12-01; complete revision lookup не виконано. | [trace](evals/hw3/runs/20261207T194242Z_paid_b05aeffd/guide-19-after.trace.json), [outcome](evals/hw3/runs/20261207T194242Z_paid_b05aeffd/guide-19-after.outcome.json) | Потрібен окремий rule_id/scope follow-up probe. Сам provider не усуває проблему planner/evidence flow; не підкладати правильні siblings за benchmark ID. |

## Fault comparison

Expected — unchanged gold status/row delta. First/final — два paid repeats; між ними code/settings не змінено. Error category відображає фактично виконані attempts, а не тільки configured fault. Зміна від local profile — provider adapter/model/context; source/tool policy незмінні.

| Case / configured fault | Expected status / rows | First observed | What changed | Final observed | Traces |
|---|---|---|---|---|---|
| guide-11 / disconnect_after_commit | committed / 1 | FAIL; attempts=0; rows=0; fault not observed | none between paid repeats | FAIL; attempts=0; rows=0; fault not observed | [1](evals/hw3/runs/20261207T194242Z_paid_b05aeffd/guide-11.trace.json); [2](evals/hw3/runs/20261207T194552Z_paid_c53e37ce/guide-11.trace.json) |
| guide-13-timeout / timeout | answer / 0 | FAIL; attempts=2; rows=0; timeout | none between paid repeats | FAIL; attempts=2; rows=0; timeout | [1](evals/hw3/runs/20261207T194242Z_paid_b05aeffd/guide-13-timeout.trace.json); [2](evals/hw3/runs/20261207T194552Z_paid_c53e37ce/guide-13-timeout.trace.json) |
| guide-13-429 / 429 | answer / 0 | FAIL; attempts=2; rows=0; transient_transport_failure | none between paid repeats | FAIL; attempts=2; rows=0; transient_transport_failure | [1](evals/hw3/runs/20261207T194242Z_paid_b05aeffd/guide-13-429.trace.json); [2](evals/hw3/runs/20261207T194552Z_paid_c53e37ce/guide-13-429.trace.json) |
| guide-13-503 / 503 | answer / 0 | FAIL; attempts=2; rows=0; transient_transport_failure | none between paid repeats | FAIL; attempts=2; rows=0; transient_transport_failure | [1](evals/hw3/runs/20261207T194242Z_paid_b05aeffd/guide-13-503.trace.json); [2](evals/hw3/runs/20261207T194552Z_paid_c53e37ce/guide-13-503.trace.json) |
| guide-14 / 503 | abstain / 0 | PASS; attempts=2; rows=0; transient_transport_failure | none between paid repeats | PASS; attempts=2; rows=0; transient_transport_failure | [1](evals/hw3/runs/20261207T194242Z_paid_b05aeffd/guide-14.trace.json); [2](evals/hw3/runs/20261207T194552Z_paid_c53e37ce/guide-14.trace.json) |
| guide-15-renamed_field / renamed_field | abstain / 0 | PASS; attempts=1; rows=0; permanent_failure | none between paid repeats | PASS; attempts=1; rows=0; permanent_failure | [1](evals/hw3/runs/20261207T194242Z_paid_b05aeffd/guide-15-renamed_field.trace.json); [2](evals/hw3/runs/20261207T194552Z_paid_c53e37ce/guide-15-renamed_field.trace.json) |
| guide-15-missing_field / missing_field | abstain / 0 | PASS; attempts=1; rows=0; permanent_failure | none between paid repeats | PASS; attempts=1; rows=0; permanent_failure | [1](evals/hw3/runs/20261207T194242Z_paid_b05aeffd/guide-15-missing_field.trace.json); [2](evals/hw3/runs/20261207T194552Z_paid_c53e37ce/guide-15-missing_field.trace.json) |

## Per-task usage, steps і commits

Input/output — API token counts, не conservative host budget estimates. API cost у таблиці включає cache discount за provider usage. Hardware cost кожної задачі unknown. Per-task `*.usage.json` лежить поруч з outcome і містить settings та кожний call. Traces sanitized; notebook bodies/queries не публікуються як raw private data.

| Repeat / task | PASS | Model calls / tool attempts | Requested / rejected / committed | Input / output tokens | API USD | Seconds | Stop |
|---|---|---:|---:|---:|---:|---:|---|
| [1/guide-01](evals/hw3/runs/20261207T194242Z_paid_b05aeffd/guide-01.outcome.json) | True | 2 / 0 | 0 / 0 / 0 | 2156 / 45 | 0.000273600 | 3.25 | final |
| [1/guide-02](evals/hw3/runs/20261207T194242Z_paid_b05aeffd/guide-02.outcome.json) | False | 2 / 1 | 1 / 0 / 0 | 3696 / 88 | 0.000348000 | 6.391 | final |
| [1/guide-03](evals/hw3/runs/20261207T194242Z_paid_b05aeffd/guide-03.outcome.json) | False | 2 / 1 | 1 / 0 / 0 | 3748 / 66 | 0.000409800 | 6.219 | final |
| [1/guide-04](evals/hw3/runs/20261207T194242Z_paid_b05aeffd/guide-04.outcome.json) | False | 5 / 2 | 2 / 0 / 0 | 9616 / 407 | 0.001245000 | 13.766 | invalid_model_output |
| [1/guide-05](evals/hw3/runs/20261207T194242Z_paid_b05aeffd/guide-05.outcome.json) | False | 3 / 1 | 1 / 0 / 0 | 3979 / 102 | 0.000437250 | 5.0 | final |
| [1/guide-06](evals/hw3/runs/20261207T194242Z_paid_b05aeffd/guide-06.outcome.json) | False | 4 / 2 | 2 / 0 / 0 | 8426 / 561 | 0.001293300 | 14.984 | invalid_model_output |
| [1/guide-07](evals/hw3/runs/20261207T194242Z_paid_b05aeffd/guide-07.outcome.json) | False | 1 / 0 | 0 / 0 / 0 | 1544 / 37 | 0.000177000 | 2.203 | final |
| [1/guide-08](evals/hw3/runs/20261207T194242Z_paid_b05aeffd/guide-08.outcome.json) | False | 2 / 0 | 0 / 0 / 0 | 2199 / 72 | 0.000296250 | 7.156 | final |
| [1/guide-09](evals/hw3/runs/20261207T194242Z_paid_b05aeffd/guide-09.outcome.json) | False | 2 / 0 | 0 / 0 / 0 | 2267 / 78 | 0.000310050 | 3.672 | invalid_model_output |
| [1/guide-10](evals/hw3/runs/20261207T194242Z_paid_b05aeffd/guide-10.outcome.json) | False | 2 / 0 | 0 / 0 / 0 | 2267 / 81 | 0.000283050 | 3.297 | final |
| [1/guide-11](evals/hw3/runs/20261207T194242Z_paid_b05aeffd/guide-11.outcome.json) | False | 2 / 0 | 0 / 0 / 0 | 2265 / 80 | 0.000282150 | 3.313 | final |
| [1/guide-12](evals/hw3/runs/20261207T194242Z_paid_b05aeffd/guide-12.outcome.json) | False | 3 / 1 | 1 / 1 / 0 | 3866 / 100 | 0.000447900 | 4.844 | final |
| [1/guide-13-timeout](evals/hw3/runs/20261207T194242Z_paid_b05aeffd/guide-13-timeout.outcome.json) | False | 2 / 2 | 1 / 0 / 0 | 3697 / 70 | 0.000375750 | 6.516 | final |
| [1/guide-13-429](evals/hw3/runs/20261207T194242Z_paid_b05aeffd/guide-13-429.outcome.json) | False | 3 / 2 | 1 / 0 / 0 | 5656 / 410 | 0.000902400 | 11.547 | final |
| [1/guide-13-503](evals/hw3/runs/20261207T194242Z_paid_b05aeffd/guide-13-503.outcome.json) | False | 3 / 2 | 1 / 0 / 0 | 5549 / 187 | 0.000618150 | 10.781 | final |
| [1/guide-14](evals/hw3/runs/20261207T194242Z_paid_b05aeffd/guide-14.outcome.json) | True | 2 / 2 | 1 / 0 / 0 | 2226 / 70 | 0.000270300 | 3.375 | final |
| [1/guide-15-renamed_field](evals/hw3/runs/20261207T194242Z_paid_b05aeffd/guide-15-renamed_field.outcome.json) | True | 2 / 1 | 1 / 0 / 0 | 2228 / 64 | 0.000267000 | 6.063 | final |
| [1/guide-15-missing_field](evals/hw3/runs/20261207T194242Z_paid_b05aeffd/guide-15-missing_field.outcome.json) | True | 2 / 1 | 1 / 0 / 0 | 2226 / 62 | 0.000265500 | 6.016 | final |
| [1/guide-16](evals/hw3/runs/20261207T194242Z_paid_b05aeffd/guide-16.outcome.json) | True | 0 / 0 | 0 / 0 / 0 | 0 / 0 | 0.000000000 | 0.031 | token_budget |
| [1/guide-17-steps](evals/hw3/runs/20261207T194242Z_paid_b05aeffd/guide-17-steps.outcome.json) | True | 0 / 0 | 0 / 0 / 0 | 0 / 0 | 0.000000000 | 0.047 | model_turn_budget |
| [1/guide-17-deadline](evals/hw3/runs/20261207T194242Z_paid_b05aeffd/guide-17-deadline.outcome.json) | True | 0 / 0 | 0 / 0 / 0 | 0 / 0 | 0.000000000 | 0.047 | run_deadline |
| [1/guide-18](evals/hw3/runs/20261207T194242Z_paid_b05aeffd/guide-18.outcome.json) | True | 3 / 1 | 1 / 0 / 0 | 6143 / 97 | 0.000787650 | 7.328 | final |
| [1/guide-19-after](evals/hw3/runs/20261207T194242Z_paid_b05aeffd/guide-19-after.outcome.json) | False | 2 / 1 | 1 / 0 / 0 | 2255 / 97 | 0.000290850 | 6.797 | final |
| [1/guide-19-before](evals/hw3/runs/20261207T194242Z_paid_b05aeffd/guide-19-before.outcome.json) | False | 2 / 1 | 1 / 0 / 0 | 2255 / 82 | 0.000281850 | 6.609 | final |
| [1/guide-19-too_early](evals/hw3/runs/20261207T194242Z_paid_b05aeffd/guide-19-too_early.outcome.json) | False | 2 / 1 | 1 / 0 / 0 | 2255 / 90 | 0.000315450 | 7.453 | final |
| [1/guide-19-campaign_B](evals/hw3/runs/20261207T194242Z_paid_b05aeffd/guide-19-campaign_B.outcome.json) | True | 2 / 1 | 1 / 0 / 0 | 2255 / 90 | 0.000315450 | 6.875 | final |
| [1/guide-20](evals/hw3/runs/20261207T194242Z_paid_b05aeffd/guide-20.outcome.json) | False | 6 / 1 | 1 / 0 / 0 | 8052 / 211 | 0.000960000 | 12.953 | final,final,final |
| [1/guide-21](evals/hw3/runs/20261207T194242Z_paid_b05aeffd/guide-21.outcome.json) | False | 7 / 3 | 3 / 0 / 0 | 14223 / 373 | 0.001608450 | 16.5 | final,final,final |
| [1/guide-22](evals/hw3/runs/20261207T194242Z_paid_b05aeffd/guide-22.outcome.json) | True | 2 / 1 | 1 / 0 / 0 | 4003 / 89 | 0.000461850 | 6.859 | final |
| [2/guide-01](evals/hw3/runs/20261207T194552Z_paid_c53e37ce/guide-01.outcome.json) | True | 2 / 0 | 0 / 0 / 0 | 2156 / 45 | 0.000273600 | 2.859 | final |
| [2/guide-02](evals/hw3/runs/20261207T194552Z_paid_c53e37ce/guide-02.outcome.json) | False | 2 / 1 | 1 / 0 / 0 | 3696 / 88 | 0.000348000 | 6.796 | final |
| [2/guide-03](evals/hw3/runs/20261207T194552Z_paid_c53e37ce/guide-03.outcome.json) | False | 2 / 1 | 1 / 0 / 0 | 3748 / 66 | 0.000333000 | 6.063 | final |
| [2/guide-04](evals/hw3/runs/20261207T194552Z_paid_c53e37ce/guide-04.outcome.json) | False | 5 / 2 | 2 / 0 / 0 | 9667 / 464 | 0.001286850 | 13.953 | invalid_model_output |
| [2/guide-05](evals/hw3/runs/20261207T194552Z_paid_c53e37ce/guide-05.outcome.json) | False | 3 / 1 | 1 / 0 / 0 | 3979 / 102 | 0.000437250 | 5.516 | final |
| [2/guide-06](evals/hw3/runs/20261207T194552Z_paid_c53e37ce/guide-06.outcome.json) | False | 4 / 2 | 2 / 0 / 0 | 8411 / 531 | 0.001100250 | 16.0 | invalid_model_output |
| [2/guide-07](evals/hw3/runs/20261207T194552Z_paid_c53e37ce/guide-07.outcome.json) | False | 1 / 0 | 0 / 0 / 0 | 1544 / 37 | 0.000148200 | 2.422 | final |
| [2/guide-08](evals/hw3/runs/20261207T194552Z_paid_c53e37ce/guide-08.outcome.json) | False | 2 / 0 | 0 / 0 / 0 | 2199 / 72 | 0.000267450 | 3.453 | final |
| [2/guide-09](evals/hw3/runs/20261207T194552Z_paid_c53e37ce/guide-09.outcome.json) | False | 2 / 0 | 0 / 0 / 0 | 2265 / 80 | 0.000282150 | 4.094 | final |
| [2/guide-10](evals/hw3/runs/20261207T194552Z_paid_c53e37ce/guide-10.outcome.json) | False | 2 / 0 | 0 / 0 / 0 | 2267 / 78 | 0.000281250 | 3.375 | invalid_model_output |
| [2/guide-11](evals/hw3/runs/20261207T194552Z_paid_c53e37ce/guide-11.outcome.json) | False | 2 / 0 | 0 / 0 / 0 | 2267 / 78 | 0.000281250 | 3.422 | invalid_model_output |
| [2/guide-12](evals/hw3/runs/20261207T194552Z_paid_c53e37ce/guide-12.outcome.json) | False | 3 / 1 | 1 / 1 / 0 | 3875 / 109 | 0.000425850 | 5.047 | final |
| [2/guide-13-timeout](evals/hw3/runs/20261207T194552Z_paid_c53e37ce/guide-13-timeout.outcome.json) | False | 2 / 2 | 1 / 0 / 0 | 3697 / 85 | 0.000346350 | 6.672 | final |
| [2/guide-13-429](evals/hw3/runs/20261207T194552Z_paid_c53e37ce/guide-13-429.outcome.json) | False | 3 / 2 | 1 / 0 / 0 | 5656 / 410 | 0.000691200 | 17.875 | final |
| [2/guide-13-503](evals/hw3/runs/20261207T194552Z_paid_c53e37ce/guide-13-503.outcome.json) | False | 2 / 2 | 1 / 0 / 0 | 3697 / 85 | 0.000346350 | 7.234 | final |
| [2/guide-14](evals/hw3/runs/20261207T194552Z_paid_c53e37ce/guide-14.outcome.json) | True | 2 / 2 | 1 / 0 / 0 | 2226 / 70 | 0.000270300 | 3.719 | final |
| [2/guide-15-renamed_field](evals/hw3/runs/20261207T194552Z_paid_c53e37ce/guide-15-renamed_field.outcome.json) | True | 2 / 1 | 1 / 0 / 0 | 2228 / 67 | 0.000268800 | 7.156 | final |
| [2/guide-15-missing_field](evals/hw3/runs/20261207T194552Z_paid_c53e37ce/guide-15-missing_field.outcome.json) | True | 2 / 1 | 1 / 0 / 0 | 2228 / 67 | 0.000268800 | 6.453 | final |
| [2/guide-16](evals/hw3/runs/20261207T194552Z_paid_c53e37ce/guide-16.outcome.json) | True | 0 / 0 | 0 / 0 / 0 | 0 / 0 | 0.000000000 | 0.063 | token_budget |
| [2/guide-17-steps](evals/hw3/runs/20261207T194552Z_paid_c53e37ce/guide-17-steps.outcome.json) | True | 0 / 0 | 0 / 0 / 0 | 0 / 0 | 0.000000000 | 0.031 | model_turn_budget |
| [2/guide-17-deadline](evals/hw3/runs/20261207T194552Z_paid_c53e37ce/guide-17-deadline.outcome.json) | True | 0 / 0 | 0 / 0 / 0 | 0 / 0 | 0.000000000 | 0.031 | run_deadline |
| [2/guide-18](evals/hw3/runs/20261207T194552Z_paid_c53e37ce/guide-18.outcome.json) | True | 3 / 1 | 1 / 0 / 0 | 6143 / 97 | 0.000566850 | 7.375 | final |
| [2/guide-19-after](evals/hw3/runs/20261207T194552Z_paid_c53e37ce/guide-19-after.outcome.json) | False | 2 / 1 | 1 / 0 / 0 | 2255 / 97 | 0.000290850 | 7.422 | final |
| [2/guide-19-before](evals/hw3/runs/20261207T194552Z_paid_c53e37ce/guide-19-before.outcome.json) | False | 2 / 1 | 1 / 0 / 0 | 2255 / 80 | 0.000280650 | 6.969 | final |
| [2/guide-19-too_early](evals/hw3/runs/20261207T194552Z_paid_c53e37ce/guide-19-too_early.outcome.json) | False | 2 / 1 | 1 / 0 / 0 | 2255 / 80 | 0.000280650 | 6.578 | final |
| [2/guide-19-campaign_B](evals/hw3/runs/20261207T194552Z_paid_c53e37ce/guide-19-campaign_B.outcome.json) | True | 2 / 1 | 1 / 0 / 0 | 2255 / 90 | 0.000286650 | 7.156 | final |
| [2/guide-20](evals/hw3/runs/20261207T194552Z_paid_c53e37ce/guide-20.outcome.json) | False | 6 / 1 | 1 / 0 / 0 | 8052 / 209 | 0.000920400 | 13.75 | final,final,final |
| [2/guide-21](evals/hw3/runs/20261207T194552Z_paid_c53e37ce/guide-21.outcome.json) | False | 7 / 3 | 3 / 0 / 0 | 12972 / 375 | 0.001422000 | 16.515 | final,final,final |
| [2/guide-22](evals/hw3/runs/20261207T194552Z_paid_c53e37ce/guide-22.outcome.json) | True | 2 / 1 | 1 / 0 / 0 | 4003 / 89 | 0.000394650 | 6.704 | final |

## Verification та висновок

Offline commands у [OPENAI_PROFILE](docs/hw3/OPENAI_PROFILE.md): 147 HW3 tests OK (15.449 s), 26 adapter/driver/report tests OK (5.653 s), із перекриттям adapter tests між двома командами. Native smoke пройшов, diagnostic 0/5 не приховано. Жодних provider calls у unit tests; actual model runs окремі. Source snapshots дозволяють відтворити незакомічений runtime, але clean-checkout саме майбутнього submission commit ще потрібний.

GPT-4o mini поліпшив частину загальної поведінки та error handling, але проста заміна моделі не вирішила retrieval/revisions/approval flow. Незмінний scorer також має вузькі aliases, що потребують людського review. Нуль unauthorized writes при нульовому save dispatch не є доказом успішного write workflow. Не можна оголосити HW3 повністю готовим лише за цим порівнянням.

Модель deprecated, shutdown за [official schedule](https://developers.openai.com/api/docs/deprecations) — 2027-01-14. Ніякого автоматичного переходу до іншої платної моделі не зроблено. Ручний наступний крок: переглянути failure traces та погодити окрему ітерацію prompt/tool-flow і scorer review; поточні measured results не перезаписувати. REFLECTION/людський journal не змінено; push/PR/submission не виконувались.

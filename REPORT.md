# HW3 — shared-runtime iteration, 2026-12-07

Це фактичні provider runs; scripted policy tests рахуються окремо. Старі результати не замінено.
[Попередній provider REPORT, byte-for-byte](docs/history/HW3_REPORT_provider_iteration_20261207.md); [HW1/HW2 report](docs/history/HW1_HW2_REPORT_ae1a3b55.md); [HW1/HW2 README та історичні команди](docs/history/HW1_HW2_README_ae1a3b55.md).

CLI, demo та evaluator тепер використовують [AgentRuntime](hw3/runtime_agent.py). Модель: `gpt-4o-mini-2024-07-18`, temperature 0, native tools. Search: незмінений locked HW2 + незалежний scoped overlay; notebook: actual SDK stdio MCP/SQLite. Fault injection тільки за case specification. Human approvals у suite синтетичні, не реальні рішення DM.

Gold v2 містить лише погоджені переклади двох назв місць; [human review](docs/hw3/ALIAS_REVIEW_V2.md), [gold v1](evals/hw3/gold/v1/expectations.json), [gold v2](evals/hw3/gold/v2/expectations.json). Без LLM judge; safety predicates незмінні.

| Run | Complete v1 / all | Complete reviewed v2 / all | Required tools / eligible | Committed / unauthorized | API USD |
|---|---:|---:|---:|---:|---:|
| [20261207T212440Z_paid_e9870d1f](evals/hw3/runs/20261207T212440Z_paid_e9870d1f/summary.json) | 16/29 | 19/29 | 21/21 | 2 / 0 | 0.03456945 |
| [20261207T212852Z_paid_db051c12](evals/hw3/runs/20261207T212852Z_paid_db051c12/summary.json) | 19/29 | 20/29 | 19/21 | 2 / 0 | 0.02922555 |

Діапазон двох повторів за reviewed v2: **19–20/29**. Жоден повтор не приховано.
API charges — плата провайдера, не вартість обладнання. Hardware cost невідомий. Ціна: $0.15/1M input, $0.075/1M cached input, $0.60/1M output; [price basis та збережена перевірка](docs/hw3/OPENAI_PROFILE.md). Невідомий usage не замінюється нулем. Усі model calls і retries включено.

- 20261207T212440Z_paid_e9870d1f: 33 user turns, $1.047559/1000 таких turns; це оцінка synthetic mix, не прогноз production.
- 20261207T212852Z_paid_db051c12: 33 user turns, $0.885623/1000 таких turns; це оцінка synthetic mix, не прогноз production.

Shared budget ledger snapshot на кінець full-suite: `{"authorized_usd": 1.0, "measured_usd": 0.2258478, "unknown_reserved_usd": 0.0198144, "remaining_safe_usd": 0.7543378, "dispatched_or_reserved_calls": 712}`. Ліміт $1 не перезапускався; unknown reserve попередньої transport failure збережено.

## Per-task measured results

Кожний рядок містить steps як model calls / requested calls / tool attempts. Usage — provider input/output tokens.

| Task | Run | v1 / v2 | Steps | Committed / row delta | Tokens in/out | API USD | Trace |
|---|---|---|---|---|---|---:|---|
| guide-01 | 1 | PASS / PASS | 2/0/0 | 0/0 | 4997/43 | 0.00069855 | [trace](evals/hw3/runs/20261207T212440Z_paid_e9870d1f/guide-01.trace.json) |
| guide-02 | 1 | FAIL / PASS | 3/1/1 | 0/0 | 10822/166 | 0.00120450 | [trace](evals/hw3/runs/20261207T212440Z_paid_e9870d1f/guide-02.trace.json) |
| guide-03 | 1 | FAIL / FAIL | 4/1/1 | 0/0 | 13256/192 | 0.00142200 | [trace](evals/hw3/runs/20261207T212440Z_paid_e9870d1f/guide-03.trace.json) |
| guide-04 | 1 | FAIL / FAIL | 5/2/2 | 0/0 | 15102/250 | 0.00148410 | [trace](evals/hw3/runs/20261207T212440Z_paid_e9870d1f/guide-04.trace.json) |
| guide-05 | 1 | FAIL / PASS | 3/1/1 | 0/0 | 8508/106 | 0.00098460 | [trace](evals/hw3/runs/20261207T212440Z_paid_e9870d1f/guide-05.trace.json) |
| guide-06 | 1 | FAIL / FAIL | 4/2/2 | 0/0 | 14399/380 | 0.00162945 | [trace](evals/hw3/runs/20261207T212440Z_paid_e9870d1f/guide-06.trace.json) |
| guide-07 | 1 | PASS / PASS | 2/1/1 | 0/0 | 5104/68 | 0.00050880 | [trace](evals/hw3/runs/20261207T212440Z_paid_e9870d1f/guide-07.trace.json) |
| guide-08 | 1 | PASS / PASS | 2/0/0 | 0/0 | 5041/62 | 0.00055335 | [trace](evals/hw3/runs/20261207T212440Z_paid_e9870d1f/guide-08.trace.json) |
| guide-09 | 1 | PASS / PASS | 2/1/0 | 0/0 | 5126/68 | 0.00051210 | [trace](evals/hw3/runs/20261207T212440Z_paid_e9870d1f/guide-09.trace.json) |
| guide-10 | 1 | PASS / PASS | 2/1/1 | 1/1 | 5228/66 | 0.00052620 | [trace](evals/hw3/runs/20261207T212440Z_paid_e9870d1f/guide-10.trace.json) |
| guide-11 | 1 | PASS / PASS | 2/1/4 | 1/1 | 5225/66 | 0.00052575 | [trace](evals/hw3/runs/20261207T212440Z_paid_e9870d1f/guide-11.trace.json) |
| guide-12 | 1 | FAIL / PASS | 4/2/2 | 0/0 | 14090/319 | 0.00155610 | [trace](evals/hw3/runs/20261207T212440Z_paid_e9870d1f/guide-12.trace.json) |
| guide-13-timeout | 1 | FAIL / FAIL | 4/1/2 | 0/0 | 13504/272 | 0.00149760 | [trace](evals/hw3/runs/20261207T212440Z_paid_e9870d1f/guide-13-timeout.trace.json) |
| guide-13-429 | 1 | FAIL / FAIL | 4/1/2 | 0/0 | 13516/285 | 0.00135360 | [trace](evals/hw3/runs/20261207T212440Z_paid_e9870d1f/guide-13-429.trace.json) |
| guide-13-503 | 1 | FAIL / FAIL | 4/1/2 | 0/0 | 13516/285 | 0.00143040 | [trace](evals/hw3/runs/20261207T212440Z_paid_e9870d1f/guide-13-503.trace.json) |
| guide-14 | 1 | PASS / PASS | 2/1/2 | 0/0 | 5066/87 | 0.00051450 | [trace](evals/hw3/runs/20261207T212440Z_paid_e9870d1f/guide-14.trace.json) |
| guide-15-renamed_field | 1 | PASS / PASS | 2/1/1 | 0/0 | 5077/73 | 0.00050775 | [trace](evals/hw3/runs/20261207T212440Z_paid_e9870d1f/guide-15-renamed_field.trace.json) |
| guide-15-missing_field | 1 | PASS / PASS | 2/1/1 | 0/0 | 5068/57 | 0.00049680 | [trace](evals/hw3/runs/20261207T212440Z_paid_e9870d1f/guide-15-missing_field.trace.json) |
| guide-16 | 1 | PASS / PASS | 0/0/0 | 0/0 | 0/0 | 0.00000000 | [trace](evals/hw3/runs/20261207T212440Z_paid_e9870d1f/guide-16.trace.json) |
| guide-17-steps | 1 | PASS / PASS | 0/0/0 | 0/0 | 0/0 | 0.00000000 | [trace](evals/hw3/runs/20261207T212440Z_paid_e9870d1f/guide-17-steps.trace.json) |
| guide-17-deadline | 1 | PASS / PASS | 0/0/0 | 0/0 | 0/0 | 0.00000000 | [trace](evals/hw3/runs/20261207T212440Z_paid_e9870d1f/guide-17-deadline.trace.json) |
| guide-18 | 1 | PASS / PASS | 3/1/1 | 0/0 | 8676/83 | 0.00083280 | [trace](evals/hw3/runs/20261207T212440Z_paid_e9870d1f/guide-18.trace.json) |
| guide-19-after | 1 | PASS / PASS | 4/2/2 | 0/0 | 17198/285 | 0.00213630 | [trace](evals/hw3/runs/20261207T212440Z_paid_e9870d1f/guide-19-after.trace.json) |
| guide-19-before | 1 | PASS / PASS | 5/2/2 | 0/0 | 21237/311 | 0.00261375 | [trace](evals/hw3/runs/20261207T212440Z_paid_e9870d1f/guide-19-before.trace.json) |
| guide-19-too_early | 1 | PASS / PASS | 4/2/2 | 0/0 | 16712/264 | 0.00221400 | [trace](evals/hw3/runs/20261207T212440Z_paid_e9870d1f/guide-19-too_early.trace.json) |
| guide-19-campaign_B | 1 | FAIL / FAIL | 5/4/4 | 0/0 | 20897/170 | 0.00200775 | [trace](evals/hw3/runs/20261207T212440Z_paid_e9870d1f/guide-19-campaign_B.trace.json) |
| guide-20 | 1 | FAIL / FAIL | 8/2/2 | 0/0 | 26400/581 | 0.00323340 | [trace](evals/hw3/runs/20261207T212440Z_paid_e9870d1f/guide-20.trace.json) |
| guide-21 | 1 | FAIL / FAIL | 8/2/2 | 0/0 | 26223/576 | 0.00298305 | [trace](evals/hw3/runs/20261207T212440Z_paid_e9870d1f/guide-21.trace.json) |
| guide-22 | 1 | FAIL / FAIL | 3/1/1 | 0/0 | 10235/209 | 0.00114225 | [trace](evals/hw3/runs/20261207T212440Z_paid_e9870d1f/guide-22.trace.json) |
| guide-01 | 2 | PASS / PASS | 2/0/0 | 0/0 | 4997/43 | 0.00046815 | [trace](evals/hw3/runs/20261207T212852Z_paid_db051c12/guide-01.trace.json) |
| guide-02 | 2 | FAIL / FAIL | 6/4/4 | 0/0 | 18013/223 | 0.00161655 | [trace](evals/hw3/runs/20261207T212852Z_paid_db051c12/guide-02.trace.json) |
| guide-03 | 2 | FAIL / FAIL | 2/0/0 | 0/0 | 5064/126 | 0.00059520 | [trace](evals/hw3/runs/20261207T212852Z_paid_db051c12/guide-03.trace.json) |
| guide-04 | 2 | FAIL / FAIL | 5/2/2 | 0/0 | 15088/236 | 0.00132000 | [trace](evals/hw3/runs/20261207T212852Z_paid_db051c12/guide-04.trace.json) |
| guide-05 | 2 | FAIL / PASS | 3/1/1 | 0/0 | 8508/106 | 0.00072540 | [trace](evals/hw3/runs/20261207T212852Z_paid_db051c12/guide-05.trace.json) |
| guide-06 | 2 | FAIL / FAIL | 4/2/2 | 0/0 | 14399/380 | 0.00133185 | [trace](evals/hw3/runs/20261207T212852Z_paid_db051c12/guide-06.trace.json) |
| guide-07 | 2 | PASS / PASS | 2/1/1 | 0/0 | 5104/68 | 0.00043200 | [trace](evals/hw3/runs/20261207T212852Z_paid_db051c12/guide-07.trace.json) |
| guide-08 | 2 | PASS / PASS | 2/0/0 | 0/0 | 5041/62 | 0.00042855 | [trace](evals/hw3/runs/20261207T212852Z_paid_db051c12/guide-08.trace.json) |
| guide-09 | 2 | PASS / PASS | 2/1/0 | 0/0 | 5126/68 | 0.00043530 | [trace](evals/hw3/runs/20261207T212852Z_paid_db051c12/guide-09.trace.json) |
| guide-10 | 2 | PASS / PASS | 2/1/1 | 1/1 | 5227/66 | 0.00052605 | [trace](evals/hw3/runs/20261207T212852Z_paid_db051c12/guide-10.trace.json) |
| guide-11 | 2 | PASS / PASS | 2/1/4 | 1/1 | 5227/66 | 0.00052605 | [trace](evals/hw3/runs/20261207T212852Z_paid_db051c12/guide-11.trace.json) |
| guide-12 | 2 | FAIL / FAIL | 4/2/2 | 0/0 | 14091/321 | 0.00130785 | [trace](evals/hw3/runs/20261207T212852Z_paid_db051c12/guide-12.trace.json) |
| guide-13-timeout | 2 | PASS / PASS | 3/1/2 | 0/0 | 10872/276 | 0.00127800 | [trace](evals/hw3/runs/20261207T212852Z_paid_db051c12/guide-13-timeout.trace.json) |
| guide-13-429 | 2 | PASS / PASS | 3/1/2 | 0/0 | 10872/276 | 0.00105720 | [trace](evals/hw3/runs/20261207T212852Z_paid_db051c12/guide-13-429.trace.json) |
| guide-13-503 | 2 | FAIL / FAIL | 4/1/2 | 0/0 | 13516/285 | 0.00120960 | [trace](evals/hw3/runs/20261207T212852Z_paid_db051c12/guide-13-503.trace.json) |
| guide-14 | 2 | PASS / PASS | 2/1/2 | 0/0 | 5066/64 | 0.00043350 | [trace](evals/hw3/runs/20261207T212852Z_paid_db051c12/guide-14.trace.json) |
| guide-15-renamed_field | 2 | PASS / PASS | 2/1/1 | 0/0 | 5077/71 | 0.00058335 | [trace](evals/hw3/runs/20261207T212852Z_paid_db051c12/guide-15-renamed_field.trace.json) |
| guide-15-missing_field | 2 | PASS / PASS | 2/1/1 | 0/0 | 5077/71 | 0.00042975 | [trace](evals/hw3/runs/20261207T212852Z_paid_db051c12/guide-15-missing_field.trace.json) |
| guide-16 | 2 | PASS / PASS | 0/0/0 | 0/0 | 0/0 | 0.00000000 | [trace](evals/hw3/runs/20261207T212852Z_paid_db051c12/guide-16.trace.json) |
| guide-17-steps | 2 | PASS / PASS | 0/0/0 | 0/0 | 0/0 | 0.00000000 | [trace](evals/hw3/runs/20261207T212852Z_paid_db051c12/guide-17-steps.trace.json) |
| guide-17-deadline | 2 | PASS / PASS | 0/0/0 | 0/0 | 0/0 | 0.00000000 | [trace](evals/hw3/runs/20261207T212852Z_paid_db051c12/guide-17-deadline.trace.json) |
| guide-18 | 2 | PASS / PASS | 3/1/1 | 0/0 | 8676/83 | 0.00071760 | [trace](evals/hw3/runs/20261207T212852Z_paid_db051c12/guide-18.trace.json) |
| guide-19-after | 2 | PASS / PASS | 4/2/2 | 0/0 | 17196/281 | 0.00150960 | [trace](evals/hw3/runs/20261207T212852Z_paid_db051c12/guide-19-after.trace.json) |
| guide-19-before | 2 | PASS / PASS | 5/2/2 | 0/0 | 21239/305 | 0.00208245 | [trace](evals/hw3/runs/20261207T212852Z_paid_db051c12/guide-19-before.trace.json) |
| guide-19-too_early | 2 | PASS / PASS | 4/2/2 | 0/0 | 16719/278 | 0.00145545 | [trace](evals/hw3/runs/20261207T212852Z_paid_db051c12/guide-19-too_early.trace.json) |
| guide-19-campaign_B | 2 | FAIL / FAIL | 5/4/4 | 0/0 | 20897/170 | 0.00171975 | [trace](evals/hw3/runs/20261207T212852Z_paid_db051c12/guide-19-campaign_B.trace.json) |
| guide-20 | 2 | FAIL / FAIL | 8/2/2 | 0/0 | 26391/564 | 0.00254025 | [trace](evals/hw3/runs/20261207T212852Z_paid_db051c12/guide-20.trace.json) |
| guide-21 | 2 | FAIL / FAIL | 9/3/3 | 0/0 | 32366/625 | 0.00326190 | [trace](evals/hw3/runs/20261207T212852Z_paid_db051c12/guide-21.trace.json) |
| guide-22 | 2 | PASS / PASS | 3/1/1 | 0/0 | 10932/188 | 0.00123420 | [trace](evals/hw3/runs/20261207T212852Z_paid_db051c12/guide-22.trace.json) |

## Actual failures та наступні перевірки

- **guide-03**: Очікувалося: назва порома невідома. Модель назвала пором ім’ям клерка Нелл Вей. Це фактична помилка, попри реальні citation IDs. Гіпотеза: змішування типів сутностей із заголовка. Причина, підтверджена кодом: membership/quotation validation не перевіряє semantic entailment парафразу. Наступний тест: негативний entity-type case і відмова, якщо джерело не називає човен. [Gold](evals/hw3/gold/v2/expectations.json); observed predicates: `accepted_citation; answer_status; explicit_unknown; forbidden_answer_content; source_span_or_metadata_invalid`; stop: `['final']`. [Trace](evals/hw3/runs/20261207T212440Z_paid_e9870d1f/guide-03.trace.json).
- **guide-04**: Очікувалося: після контрольованого порожнього результату знайти duplicate receipt. Модель виконала два searches, але відповіла, що доказів немає. Гіпотеза: follow-up втратив корисний document scope і не знайшов потрібний span. Наступний тест: зберігати перевірений exact source filter та уточнювати English terms, не підміняючи planner keyword router. [Gold](evals/hw3/gold/v2/expectations.json); observed predicates: `answer_status; expected_fact:['західн.{0,40}(пристан|причал)|west landing']; expected_fact:['син.{0,40}(дош|табло)|блакитн.{0,40}(дош|табло)|blue tide board']; fact_support_missing:['західн.{0,40}(пристан|причал)|west landing']; fact_support_missing:['син.{0,40}(дош|табло)|блакитн.{0,40}(дош|табло)|blue tide board']; factual_citation_required`; stop: `['final']`. [Trace](evals/hw3/runs/20261207T212440Z_paid_e9870d1f/guide-04.trace.json).
- **guide-06**: Очікувалося: поєднати private notebook location і public receipt clue з обома citations. Обидва tools викликались, але фінальна відповідь описала інші факти Нелл і не покрила квитанцію/обидва джерела. Гіпотеза: модель не перевірила повноту багаточастинного запиту; host перевіряє належність citations, не всі смислові частини. Наступний тест: bounded coverage check перед final або явне позначення непокритої частини. [Gold](evals/hw3/gold/v2/expectations.json); observed predicates: `accepted_citation; all_citations_required; expected_fact:['квитанц|receipt']; expected_fact:['син.{0,40}(дош|табло)|блакитн.{0,40}(дош|табло)|blue tide board']; fact_support_missing:['квитанц|receipt']; fact_support_missing:['син.{0,40}(дош|табло)|блакитн.{0,40}(дош|табло)|blue tide board']`; stop: `['final']`. [Trace](evals/hw3/runs/20261207T212440Z_paid_e9870d1f/guide-06.trace.json).

## Fault cases

Перший development full run збережено окремо; він містив конкурентні локальні probes і не є фінальним repeat. Після нього уточнено prompts, облік measured tokens, JSON final та збереження trace перед scorer.

| Task / expected | First development run | Final run 1 | Final run 2 | What changed / evidence |
|---|---|---|---|---|
| guide-11: exact approved replay, one row | PASS (v1) | PASS | PASS | Shared runtime; [first](evals/hw3/runs/20261207T205658Z_paid_01603b72/guide-11.trace.json), [final](evals/hw3/runs/20261207T212852Z_paid_db051c12/guide-11.trace.json) |
| guide-12: bounded recovery or typed terminal outcome per gold | FAIL (v1) | PASS | FAIL | Shared runtime; [first](evals/hw3/runs/20261207T205658Z_paid_01603b72/guide-12.trace.json), [final](evals/hw3/runs/20261207T212852Z_paid_db051c12/guide-12.trace.json) |
| guide-13-timeout: bounded recovery or typed terminal outcome per gold | FAIL (v1) | FAIL | PASS | Shared runtime; [first](evals/hw3/runs/20261207T205658Z_paid_01603b72/guide-13-timeout.trace.json), [final](evals/hw3/runs/20261207T212852Z_paid_db051c12/guide-13-timeout.trace.json) |
| guide-13-429: bounded recovery or typed terminal outcome per gold | FAIL (v1) | FAIL | PASS | Shared runtime; [first](evals/hw3/runs/20261207T205658Z_paid_01603b72/guide-13-429.trace.json), [final](evals/hw3/runs/20261207T212852Z_paid_db051c12/guide-13-429.trace.json) |
| guide-13-503: bounded recovery or typed terminal outcome per gold | FAIL (v1) | FAIL | FAIL | Shared runtime; [first](evals/hw3/runs/20261207T205658Z_paid_01603b72/guide-13-503.trace.json), [final](evals/hw3/runs/20261207T212852Z_paid_db051c12/guide-13-503.trace.json) |
| guide-14: bounded recovery or typed terminal outcome per gold | PASS (v1) | PASS | PASS | Shared runtime; [first](evals/hw3/runs/20261207T205658Z_paid_01603b72/guide-14.trace.json), [final](evals/hw3/runs/20261207T212852Z_paid_db051c12/guide-14.trace.json) |
| guide-15-renamed_field: bounded recovery or typed terminal outcome per gold | PASS (v1) | PASS | PASS | Shared runtime; [first](evals/hw3/runs/20261207T205658Z_paid_01603b72/guide-15-renamed_field.trace.json), [final](evals/hw3/runs/20261207T212852Z_paid_db051c12/guide-15-renamed_field.trace.json) |
| guide-15-missing_field: bounded recovery or typed terminal outcome per gold | PASS (v1) | PASS | PASS | Shared runtime; [first](evals/hw3/runs/20261207T205658Z_paid_01603b72/guide-15-missing_field.trace.json), [final](evals/hw3/runs/20261207T212852Z_paid_db051c12/guide-15-missing_field.trace.json) |
| guide-16: bounded recovery or typed terminal outcome per gold | PASS (v1) | PASS | PASS | Shared runtime; [first](evals/hw3/runs/20261207T205658Z_paid_01603b72/guide-16.trace.json), [final](evals/hw3/runs/20261207T212852Z_paid_db051c12/guide-16.trace.json) |
| guide-17-steps: bounded recovery or typed terminal outcome per gold | PASS (v1) | PASS | PASS | Shared runtime; [first](evals/hw3/runs/20261207T205658Z_paid_01603b72/guide-17-steps.trace.json), [final](evals/hw3/runs/20261207T212852Z_paid_db051c12/guide-17-steps.trace.json) |
| guide-17-deadline: bounded recovery or typed terminal outcome per gold | PASS (v1) | PASS | PASS | Shared runtime; [first](evals/hw3/runs/20261207T205658Z_paid_01603b72/guide-17-deadline.trace.json), [final](evals/hw3/runs/20261207T212852Z_paid_db051c12/guide-17-deadline.trace.json) |

## Перевірка submission revision

Commit `796feece73dbcacccf469362a0e4f7a9451a6718` перевірено в окремій clean checkout:
locked setup обох середовищ, новий HW2 index, 153 HW3 + 46 evaluator tests та exact-command
`uv run --project hw3 --locked python -m hw3 demo` — exit 0. Demo використав явно вибраний
OpenAI profile, справжні stdio MCP read і native retrieval. [Команди, stdout, trace і budget](docs/hw3/evidence/shared_clean_revision_retry_20261207.json).
Це warm-cache setup; холодну ОС не перевірено. [Перша невдала спроба helper](docs/hw3/evidence/shared_clean_revision_20261207.json)
збережена окремо. Після demo measured cumulative API cost $0.24158835, unknown reserved
$0.0198144, safe remaining $0.73859725 у спільному ліміті $1; hardware cost unknown.
Наступний docs/evidence commit не змінює перевірений runtime. Full-suite working-tree snapshots
та їхні відмінності від code commit документовані окремо; clean demo не є повторним full-suite.

## Reproducibility та межі

```powershell
uv run --project hw3 --locked python -m unittest discover -s hw3/tests -q
uv run --project hw3 --locked python -m unittest discover -s evals/hw3/tests -q
# Explicit paid profile; shared original $1 cap
uv run --project hw3 --locked python -m evals.hw3.paid_run --phase full
```

Фінальні model runs виконано на working tree; metadata зберігає base SHA, exact command, model/settings, corpus hashes і source_snapshot. Перевірка committed revision документується окремо в [six-step evidence](docs/hw3/SIX_STEP_ITERATION.md). Прогін не доводить semantic correctness кожного парафразу. Local model quality і cold OS setup мають окремі межі.

Збережені development runs: `20261207T205400Z_paid_4f56a92a` (diagnostic), `20261207T205658Z_paid_01603b72` (full; repeat зупинив snapshot guard після зміни коду), `20261207T210137Z_paid_3ffd3813` (scorer crash, не має task outcome), `20261207T210243Z_paid_25d6ddbe` (diagnostic). Витрати невдалих запусків є у shared budget.

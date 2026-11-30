# Held-out E2E · 30.11.2026

Статус: **incomplete**, exit code **2**. Усі 20 питань мають справжні людські approvals; ans16 схвалено 30.11.2026. Створено freeze/runtime. Еталони, prompts і thresholds_v1 не змінено після схвалення.

[Повний звіт](../results/hw2/e2e_v2/20261130T095555Z_414dbecb/report.json) містить точні inputs/contexts через answer logs, model/prompt/index fingerprints, per-question references і judge verdicts. [Офлайн-перевірка](../results/hw2/e2e_v2/20261130T095555Z_414dbecb/offline_consistency.json).

## Метрики

| Показник | Фактичне значення |
|---|---:|
| answer_execution_errors | 3 |
| answerable | 15 |
| answerable_coverage | 0.2 |
| assessed_claims | 6 |
| binary_answer_quality | 0.35 |
| calibration_agreement | 0.8571428571428571 |
| calibration_eval_errors | 0 |
| calibration_reviewed_answers | 14 |
| citation_validity | 1.0 |
| correct_abstention_rate | 1.0 |
| essential_fact_match | 0.10526315789473684 |
| expected_citation_coverage | 0.21052631578947367 |
| faithfulness | 0.16666666666666666 |
| generated_records | 20 |
| judge_eval_errors | 1 |
| questions | 20 |
| retrieval_recall_at_5 | 0.9473684210526315 |
| scored_records | 19 |
| supported_claims | 1 |
| unanswerable | 5 |
| wrong_abstention_rate | 0.6 |

Faithfulness рахується лише для успішно оцінених claims; це не якість усіх відповідей. Порожні відповіді не отримують 1. Fact matches — детерміновані aliases, не доказ entailment; structural citation validity окрема від semantic support.

## Недосягнуті пороги якості

- {'metric': 'binary_answer_quality', 'minimum': 0.8, 'observed': 0.35}
- {'metric': 'essential_fact_match', 'minimum': 0.8, 'observed': 0.10526315789473684}
- {'metric': 'answerable_coverage', 'minimum': 0.8, 'observed': 0.2}
- {'metric': 'faithfulness', 'minimum': 0.9, 'observed': 0.16666666666666666}
- {'metric': 'expected_citation_coverage', 'minimum': 0.9, 'observed': 0.21052631578947367}
- {'maximum': 0.2, 'metric': 'wrong_abstention_rate', 'observed': 0.6}

## Помилки виконання / неповнота

- scored_records: incomplete (19/20)
- {'maximum': 0, 'metric': 'answer_execution_errors', 'observed': 3}
- {'maximum': 0, 'metric': 'judge_eval_errors', 'observed': 1}

## Питання

| ID | Facts found/required | Retrieval found/required | Binary judge | Faithfulness supported/assessed | Error |
|---|---:|---:|---|---:|---|
| ans01 | 0/1 | 1/1 | fail | 0/0 |  |
| ans02 | 0/2 | 2/2 | fail | 0/0 |  |
| ans03 | 0/1 | 0/1 | fail | 0/0 |  |
| ans04 | 0/2 | 2/2 | fail | 0/0 |  |
| ans05 | 1/1 | 1/1 | pass | 0/0 | ValueError: Atom is not an ordered verbatim source substring |
| ans06 | 0/1 | 1/1 | fail | 0/0 |  |
| ans07 | 0/1 | 1/1 | pass | 0/0 |  |
| ans08 | 0/1 | 1/1 | fail | 0/0 | answer execution error |
| ans09 | 1/2 | 2/2 | pass | 1/3 |  |
| ans10 | 0/1 | 1/1 | fail | 0/0 | answer execution error |
| ans11 | 0/2 | 2/2 | fail | 0/0 |  |
| ans12 | 0/1 | 1/1 | fail | 0/0 | answer execution error |
| ans13 | 0/1 | 1/1 | fail | 0/0 |  |
| ans14 | 0/1 | 1/1 | fail | 0/0 |  |
| ans15 | 0/0 | 0/0 | fail | 0/0 |  |
| ans16 | 0/1 | 1/1 | pass | 0/3 |  |
| ans17 | 0/0 | 0/0 | pass | 0/0 |  |
| ans18 | 0/0 | 0/0 | pass | 0/0 |  |
| ans19 | 0/0 | 0/0 | pass | 0/0 |  |
| ans20 | 0/0 | 0/0 | fail | 0/0 |  |

Конкретні execution failures: ans08 і ans12 — supporting span відсутній у цитованому чанку; ans10 — кількість semantic verdicts не відповідає кількості claims. Ці відмови не зараховані як правильні abstentions. Для ans05 judge повернув атом, який не є впорядкованим дослівним підрядком; faithfulness оцінку відхилено як eval_error. Помилки збережено без повторного запуску для отримання кращого результату.

ans16: retrieval правильно передав чинну версію 2.0, але answerer навів лише «Two blue lamps no longer authorize departure.» і пропустив потрібну одну бурштинову лампу. Це неповна відповідь, попри коректний document/version scope; підстав виправляти схвалений еталон немає.

## Витрати й обмеження

Зовнішня API-плата: **$0**. Локальний час: 317.39 с. Answer calls: 26, tokens input/output: 18521/1338. Judge calls: 29, tokens: 27650/1342. Час/обладнання/електрика не безкоштовні; їхню грошову вартість не вимірювали. Наявний індекс використано повторно.

Answerer і judge — той самий локальний qwen2.5:3b, що створює ризик спільних помилок. Попередній calibration agreement 12/14 (85,7%) є tuning на тому самому наборі, не незалежною перевіркою. Judge помилився на двох правильних відмовах. Ці обмеження залишаються чинними.

## Виконані команди й файли

Записано тільки реальне approval ans16 у candidates.jsonl та human_review_20261130.json; оновлено validation/WORKSHEET, створено freeze.json/runtime.jsonl. Тест review gate оновлено під approved стан зі збереженням негативної перевірки на копії. Документацію оновлено; runtime-код, промпти, пороги й старі результати не змінено.

```powershell
.\.tools\bin\uv.exe run --project hw2 --locked python -m hw2.answer_set --freeze
.\.tools\bin\uv.exe run --project hw2 --locked python -m evals.hw2.e2e
.\hw2\.venv\Scripts\python.exe -m unittest discover -s evals/hw2/answers -q
.\hw2\.venv\Scripts\python.exe -m unittest discover -s evals/hw2/e2e_tests -q
.\hw2\.venv\Scripts\python.exe -m unittest discover -s evals/hw2/scoring_tests -q
.\hw2\.venv\Scripts\python.exe .tools/summarize_final_e2e.py
git diff --check
```

33 тести пройшли. Перший freeze у sandbox отримав Access denied до локального index; повтор із необхідним доступом успішний. Повторний freeze не запускати: перезапис захищений. E2E-команда створює новий run і повертає nonzero при низькій якості або неповноті. Push не виконувався.

Наступний крок — проаналізувати зафіксовані помилки на development/calibration даних. Не редагувати held-out еталони або знижувати пороги. Цей набір уже використано для оцінювання; після налаштування за його результатами наступний прогін не буде новою незалежною held-out перевіркою. Повторних людських approvals зараз не потрібно.

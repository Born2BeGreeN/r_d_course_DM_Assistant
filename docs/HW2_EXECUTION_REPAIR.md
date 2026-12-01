# HW2: усунення execution errors · 30.11.2026

Мета цього кроку — повна генерація й оцінювання 20/20 без зміни gold labels. Завершене оцінювання не означає проходження порогів якості.

**Результат: мету виконано.** [Run 20261130T191515Z_526ce0fc](../results/hw2/e2e_v3/20261130T191515Z_526ce0fc/report.json): generated **20/20**, scored **20/20**, answer execution errors **0**, judge eval errors **0**, infrastructure failures **0**. Процес завершився кодом **1 / grade_failed** через незмінні пороги якості.

| Метрика | Фактичний результат |
|---|---:|
| Binary answer quality | 7/20 = 35% |
| Essential fact match | 3/19 = 15,79% |
| Expected document/section citation coverage | 6/19 = 31,58% |
| Retrieval Recall@5 | 18/19 = 94,74% |
| Answerable coverage | 4/15 = 26,67% |
| Wrong abstentions | 11/15 = 73,33% |
| Correct abstentions | 5/5 = 100% |
| Faithfulness: supported/assessed claims | 2/8 = 25% |
| Structural citation validity | 4/4 = 100% |

Не пройдено сім quality checks: answer quality, facts, answerable coverage, faithfulness, expected citations, calibration agreement, wrong-abstention rate. Значення 7/20 — оцінка слабко узгодженого judge, а не новий людський verdict. Відповідь і кожен atomic claim можуть мати різні binary/faithfulness verdicts; ці розбіжності не приховані.

Повний E2E: **428,70 с**, **49 answer-path calls + 32 judge calls**, answer tokens **49 523 input / 2795 output**, judge tokens **23 179 input / 1748 output**; зовнішня API-плата **$0**, локальна грошова вартість compute не виміряна. Format retries у цьому прогоні — **0**; найбільша фактична input telemetry — 2114 tokens. Попередні результати не перезаписані.

Після завершення офлайн перевірено всі 20 унікальних IDs, SHA-256 answer logs, повторний deterministic scoring, агрегати, бюджети всіх 81 calls, чинність frozen hashes і повторний розрахунок gate exit 1. Усі ці перевірки пройшли.

**Ваша дія:** для завершення цього виправлення нічого додатково виконувати чи повторно схвалювати не потрібно. Наступний окремий крок — покращення повноти відповідей і надійності judge на development evidence без зміни gold/thresholds. Зміни локальні на `hw2-rag-evals`; commit/push і новий GitHub Actions run не виконувалися.

## Причини та зміни

Історичний локальний [run 20261130T095555Z_414dbecb](../results/hw2/e2e_v2/20261130T095555Z_414dbecb/report.json) мав 20 generated / 19 scored, 3 answer execution errors і 1 judge error:

| Запис | Реальна помилка | Виправлення |
|---|---|---|
| ans08, ans12 | `Supporting span absent from cited chunk` | answer_v5 вибирає дозволені span IDs; текст, offsets і citation відновлюються кодом із фактично packed chunks. |
| ans10 | `Semantic verdict count mismatch` | verify_v4 повертає один schema-validated verdict на один claim. |
| ans05 | `Atom is not an ordered verbatim source substring` | boundaries_v2 вибирає межі слів; код утворює впорядковані ділянки, що повністю покривають незмінний текст. |

Binary_v3 усуває дублювання answer/claims/spans та зайвих metadata у judge payload, зберігаючи сам текст відповіді з citations, усі supplied chunks, scope і reference facts. **Рубрика binary_v2 не змінена.** На 20 архівних inputs максимальна консервативна оцінка повного binary request з output — 5295/8192; для нового answer selection — 7872/8192. Кожен реальний виклик перевіряє свій бюджет та фактичну input-token telemetry.

У `hw2/contracts.py` дозволено лише один повтор для помилки формату/незавершеного output. Обидві спроби журналюються. Timeout, відсутність моделі, перевищення бюджету чи повторно невалідний verdict не перетворюються на успішну відмову. Невідомі цитати та cross-scope evidence відхиляються. Семантичні перевірки залишилися обов’язковими: exact quote не є доказом entailment.

## Заморожування та незмінність даних

- Нові snapshots: [freeze_v3](../evals/hw2/answers/freeze_v3.json), [run_protocol_v3](../evals/hw2/policies/run_protocol_v3.json). Попередні snapshots і результати збережені.
- Gold SHA-256: `40dbe4136938bd8656341aed9d1055ae9846256117bc17333420f28d3ae4e497`.
- Пороги залишилися [thresholds_v1](../evals/hw2/policies/thresholds_v1.json), SHA-256 `96bcddb773656fbac0088c7838d97439b1086d41491c03dc7278681eec8c5e2f`.
- Порівняння з Git HEAD підтвердило незмінні candidates, runtime questions/scopes, original freeze, manual calibration reviews, chunks, manifest і selected strategy. HW1 та unrelated work не редагувалися.
- qwen2.5:3b, digest `357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b`; вікно 8192, evidence cap 2000, output cap 768 (binary judge 512), temperature 0, top_p 0.9. Платних API-викликів немає.

## Повторна калібровка

[Run 20261130T191233Z_6a870920](../results/hw2/calibration_v3/20261130T191233Z_6a870920/report.json): 14/14 реальних judge verdicts, 0 eval errors, **11/14 = 78,57% agreement**. Чинний minimum 80% не пройдено; попередня калібровка v2 мала 12/14. Human labels не передавалися моделі.

| Human → / judge ↓ | Judge pass | Judge fail |
|---|---:|---:|
| Human pass | 6 | 0 |
| Human fail | 3 | 5 |

False passes: **cal_dev02, cal_dev04, cal_dev11**. Точні відповіді, причини judge та manual verdicts є у звіті. Використано той самий уже переглянутий набір: це повторне налаштування/перевірка, а не незалежна валідація. Answerer і judge використовують однакову модель, тому можливі корельовані помилки. Calibration: 14 calls, 12 933 input / 771 output tokens, 50,74 с, зовнішня API-плата $0; compute не безкоштовний.

## Виконані перевірки

- 61 offline test: `answer` 12, `answers` 9, `scoring_tests` 13, `e2e_tests` 11, `ci_tests` 6, `execution_tests` 10. Команда для кожної папки: `.\hw2\.venv\Scripts\python.exe -m unittest discover -s evals/hw2/<папка>`. Синтетичні fixtures не використовуються як benchmark evidence.
- `.\hw2\.venv\Scripts\python.exe -m evals.hw2.calibrate_v3`: справжні 14 незалежних локальних оцінок ваших незмінних calibration answers.
- Чотири справжні development smoke calls через `hw2.answer.run`: [cal_dev01](../results/hw2/answers/20261130T191400Z_82ad7cb7.json), [cal_dev02](../results/hw2/answers/20261130T191415Z_637cb79d.json), [cal_dev03](../results/hw2/answers/20261130T191433Z_ad706c35.json), [cal_missing](../results/hw2/answers/20261130T191450Z_b2826146.json). Execution errors 0; перший answered, решта abstained. Це не чотири quality passes.
- `evals.hw2.e2e.preflight()` повернув порожній список блокерів перед inference; усі 20 human approvals чинні.
- `.\hw2\.venv\Scripts\python.exe -m evals.hw2.ci profile`: exit 0, поточний Ollama/model digest і нова calibration сумісні. Це локальна перевірка, не GitHub Actions run.
- `git -c core.whitespace=cr-at-eol diff --check -- hw2 evals/hw2 prompts/hw2 docs`: exit 0; CRLF враховано як допустиме завершення рядків, frozen bytes не перенормалізуються.

Повна команда з кореня репозиторію (реальні retrieval, generation, deterministic scoring і обидва judge stages):

```powershell
$env:UV_CACHE_DIR="$PWD\.uv-cache"
$env:UV_PYTHON_INSTALL_DIR="$PWD\.tools\python"
$env:PYTHONIOENCODING='utf-8'
.\.tools\bin\uv.exe run --project hw2 --locked python -m evals.hw2.e2e
$LASTEXITCODE
```

Коди: 0 — усі пороги пройдені; 1 — execution завершений, якість нижче порогів; 2 — неповне виконання або помилка передумов. CI імпортує той самий поточний e2e runner і binary_v3 profile; новий remote run без push не виконувався.

## Обмеження

Екстрактивний каталог не пропонує фрагменти без завершальної пунктуації або довші за 500 символів. Через це корисні facts у таблицях можуть бути недоступні. Модель усе ще може вибрати нерелевантний текст, відхилити правильний факт або невдало розбити compound claim. Слабка калібровка залишається видимою. Повтор held-out після діагностики його попередніх failures — регресійна перевірка; його не можна представляти як незалежне вимірювання на жодного разу не переглянутому тесті.

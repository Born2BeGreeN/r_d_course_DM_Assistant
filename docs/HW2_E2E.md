# HW2 · E2E gate та порівняння судді · 28.11.2026

Поточні команди HW2 та перевірки профілю Qwen3 наведено в [README](../README.md#hw2-quickstart).

## Архівний результат · 30.11.2026

Власник схвалив остаточний ans16; усі 20 approvals перевірені, створено reviewed freeze/runtime. Dataset SHA-256: `40dbe4136938bd8656341aed9d1055ae9846256117bc17333420f28d3ae4e497`. Еталони, prompts і thresholds_v1 незмінні.

Виконано справжній local-only E2E: 20 generation records, 19/20 завершених оцінок, **incomplete, exit code 2**. Retrieval 18/19 required facts (94,7%); binary quality 7/20 (35%); essential fact matches 2/19; coverage 3/15 (20%); правильні відмови 5/5, неправильні 9/15. Faithfulness 1/6 assessed claims; структурна валідність цитат 100% не доводить semantic support.

Три answer execution errors і одна judge error блокують completeness gate; окремо не досягнуті шість quality thresholds. 33 офлайн-тести пройшли; aggregate metrics, hashes і належність citations до packed context перевірено повторно. Локальний час 317,39 с, зовнішня API-плата $0; compute не безкоштовний.

[Повний звіт, помилки, команди та наступний крок](HW2_FINAL_RUN_20261130.md). Схвалювати ans16 повторно не потрібно. Наступний крок — діагностика на development/calibration даних; не підганяти held-out еталони або пороги. Нижче збережено історію: старі pending-статуси більше не описують поточний стан.


**Оновлення 29.11.2026:** технічне включення Lantern Quay 1.0/2.0 завершено. Новий корпус PDF/HTML: **34 редакції, 33 логічні документи, 949 чанків**. Старі 943 чанки незмінні. ans16 тепер має справжній chunk ID; залишилися тільки його остаточний human review і наступний freeze. Ваші 19 інших approvals і 14 calibration verdicts збережені. Фінальну якість ще не виміряно.

[Точна наступна дія для вас](HW2_ANS16_REVIEW.md).

## Реальне повторне calibration-оцінювання

Перевірено 14 заповнених human verdicts і SHA-256 відповідей. `binary_v2` отримав **ті самі** відповіді, питання, scope, фактичний packed context та evaluator-only references; human verdicts і notes не входили до prompt. Нова генерація відповідей не виконувалася. [Повний запис inference і порівняння](../results/hw2/calibration_v2/20261128T134311Z_f30f85f6/report.json).

**Agreement = 12 однакових binary verdicts / N=14 = 85,7%.** У знаменнику всі 14 випадків; eval_error = 0. Рядки — людина, стовпці — judge:

| | Judge pass | Judge fail |
|---|---:|---:|
| Human pass | 4 | 2 |
| Human fail | 0 | 8 |

Розбіжності:

- **cal_missing:** ви поставили pass за правильну відмову щодо дати народження Nell Vey; judge поставив fail, назвавши відповідь неправильною/невідповідною scope.
- **cal_wrong_scope:** ви поставили pass за відмову відповідати про Nell Vey за іншою пригодою; judge поставив fail, пославшись на відсутність потрібної інформації. Саме ця відсутність мала обґрунтовувати відмову.

На цій вибірці judge правильно прийняв 4/6 людських pass і відхилив 8/8 fail, але помилився на **обох правильних відмовах (0/2)**. Сукупний поріг agreement пройдено; це не доводить надійності щодо відмов або загальної каліброваності.

Попередній v1 збережено: agreement з повним знаменником **2/14 (14,3%)**, а не лише 2/4 оцінених; 10 eval_error. Його 2x2 для завершених binary оцінок: human pass → judge pass 0 / fail 2; human fail → judge pass 0 / fail 2. Решта 10 — окрема категорія помилок, не pass і не вигаданий binary fail.

## Версії, рубрика та обмеження

`binary_v2` використовує ту саму змістову людську рубрику: повна правильна відповідь із підтвердженими цитатами або обґрунтована відмова; неповнота, помилки, непідтверджені факти чи неправильні відмови — fail. Новий окремий prompt і strict схема спрощують колишні багатозначні correctness verdicts до pass/fail. Це **нова версія оцінювача**, створена після аналізу помилок v1. Оцінка на тому самому наборі — tuning/resubstitution, **не незалежна валідація**. Нових людських verdicts не генерували.

Answerer і judge використовують один локальний **qwen2.5:3b** з digest `357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b`: можливі спільні помилки й упередження. Judge: temperature=0, top_p=.9, context=8192, output=512, timeout=180 s; prompt `evals/hw2/judge/prompts/binary_v2.txt`. Усі payload, raw responses, usage, settings і hashes записано. N=14 малий, відповіді витягові, вісім людських fail; переважання fail дозволяє тривіальному always-fail отримати 8/14. Correct abstentions представлені лише двома прикладами. Calibration не дорівнює фінальній RAG-якості.

Для E2E semantic faithfulness окремо застосовуються `atomic_v1` і `faithfulness_v1`, з тими самими strict перевірками дослівності/повноти розбиття. Старий correctness_v1 у новому E2E не викликається — його роль виконує binary_v2. Перевірка structural citations не підміняє entailment. Відсутній judge, timeout/schema error або неповна атомізація не перетворюються на pass.

## Пороги, зафіксовані до held-out outcomes

[thresholds_v1.json](../evals/hw2/policies/thresholds_v1.json) містить rationale та хеші development evidence. Це мінімальні цілі якості, обрані з огляду на слабкий baseline (6/14 людських pass і coverage 4/12), а не статистично оптимізовані пороги. Їх не підганяли під held-out чи знижували для green run.

| Показник | Поріг |
|---|---:|
| Binary answer quality на всіх 20 питаннях | ≥ 0,80 |
| Essential fact/alias matches | ≥ 0,80 |
| Answerable coverage | ≥ 0,80 |
| Faithfulness: supported / assessed claims | ≥ 0,90 |
| Очікувані document/section/page-or-anchor citations | ≥ 0,90 |
| Structural citation validity | 1,00 |
| Правильні відмови серед unanswerable | ≥ 0,80 |
| Неправильні відмови серед answerable | ≤ 0,20 |
| Retrieval Recall@5 за required fact evidence | ≥ 0,90 |
| Calibration agreement, усі N; мінімум 10 human reviews | ≥ 0,80 |
| Answer/judge/calibration execution errors | 0 |

Потрібно рівно **20** reviewed questions, **15** answerable / **5** unanswerable, **20** generation records та **20** завершених scoring records. Альтернативні overlapping chunks не збільшують кількість required facts. Пропущені факти/питання залишаються у знаменниках; неповна оцінка завжди провалює completeness gate. Faithfulness 0/0 — null, не 1. Always-abstain не пройде quality, facts, coverage та wrong-abstention пороги.

`run_protocol_v1.json` збережено історично. Новий `run_protocol_v2.json` зв’язує оновлений corpus/index/strategy, ті самі пороги, calibration report, коди, prompts і залежності хешами. Числові пороги та очікувані відповіді не змінено; reviewed freeze потребує ans16 approval.

## Одна команда

З кореня після наявного setup:

```powershell
uv run --project hw2 --locked python -m evals.hw2.e2e
```

Якщо uv не у PATH, використайте `.\.tools\bin\uv.exe` замість `uv`.

Коди процесу: **0** — усі вимоги виконані; **1** — завершена оцінка не досягла grade thresholds; **2** — відсутні prerequisites або неповна/помилкова execution. У PowerShell код дочірньої команди доступний через `$LASTEXITCODE`.

Після схвалення/freeze команда виконує справжні retrieval → packing → local generation → deterministic scoring → binary judge → atomic faithfulness для всіх runtime questions. Gold приєднується лише після `invoke(RuntimeQuestion)`. Версіонований результат містить per-question reference comparisons, посилання й SHA-256 реальних answer logs (повні prompt payload та evidence IDs), judge traces, retrieval ranks, metrics, thresholds, fingerprints і cost telemetry. Існуючі результати не перезаписуються.

**Фактичний запуск 29.11:** [blocked report v2](../results/hw2/e2e_v2/20261129T005302Z_3ea2d6a5/report.json). Лише два блокери: `Missing human review: ans16` та `Missing reviewed dataset freeze.json`. Генерацій 0, метрики null, grade failures порожні. Старий v1 report збережено. Це блокування передумов, не виміряна якість.

## Виконання та витрати

Реально виконано `python -m evals.hw2.calibrate_v2` (14 локальних викликів), тести e2e_tests і скорерів, а також наведену locked uv E2E-команду. Інтеграційний тест повного шляху на 20 **синтетичних** записах використовує mocks і тимчасовий каталог; це перевірка коду, не RAG-результат.

- Calibration v2: **55,54 с**, 14 judge calls, **17 286 input / 452 output tokens**; нових answer calls та embeddings — 0.
- Зовнішня API-плата цього кроку — **$0**. Локальні CPU/GPU, електрика та час не безкоштовні; їхню грошову вартість не виміряно.
- Held-out заблокований до моделей: 0 answer/judge calls. Фактичної вартості генерації 1000 відповідей не вимірювали; для local-only зовнішня API-плата була б нульовою, але compute — ні. Одноразову індексацію в цьому кроці не повторювали. Платного профілю немає.

Історична наступна дія станом на 29.11: [переглянути остаточний ans16](HW2_ANS16_REVIEW.md), повідомити рішення й фактичну дату. Технічний етап завершено: 13 реальних пошукових scopes і стабільний повтор пройшли, редакції ізольовані. Індексація та reranker працювали локально; answer/judge calls цього оновлення — 0. Після вашого рішення можна виконати freeze та E2E. Повторювати інші ручні оцінки не потрібно.

## Поточний стан · 30.11.2026

Ви схвалили ans16 30.11; усі 20 approvals чинні, повторний ручний review не потрібний. Після першого E2E та діагностики execution errors додано окремі `freeze_v3.json` / `run_protocol_v3.json`; стара історія збережена. Команда вище тепер використовує answer_v5/verify_v4, binary_v3 та boundaries_v2/faithfulness_v1.

Актуальні результати, причини виправлень, калібровка та виконані перевірки: [HW2_EXECUTION_REPAIR.md](HW2_EXECUTION_REPAIR.md). Gold labels і quality thresholds не змінено. Повний scoring та проходження quality gate оцінюються окремо; слабку калібровку чи низьку якість не можна усунути зміною manual labels.

### Оновлення 01.12.2026

Поточний runtime — answer_v8 із select_v7/verify_v7, assertion-shape guard, freeze/protocol **v4**. Налаштований лише на development/calibration питаннях: facts 2/19 → 7/19, answerable coverage 5/12 → 8/12. [Докази й обмеження](HW2_PACKING_COMPLETENESS.md). Judge та thresholds не змінено. Команда E2E тепер створить **новий v4** run; його ще не запускали, тому попередні v3 20/20 не є перевіркою поточної версії. Повторний manual review gold не потрібний.


## HW2: актуальний remote run · 01.12.2026

[GitHub Actions 46543571118](https://github.com/Born2BeGreeN/r_d_course_DM_Assistant/actions/runs/46543571118) для commit `78362c2dc909eda457cf2fed0343c60bf2c46865` завершився **failure / grade_failed / exit 1**. Реальне виконання поточного answer_v8 / protocol v4: **generated 20/20, scored 20/20, answer errors 0, judge errors 0, infrastructure failures 0**. Це новий clean-run результат; попередні локальні й remote вимірювання збережено.

Факти **7/19**, expected citation coverage **11/19**, answerable coverage **11/15**, wrong abstentions **4/15**, correct abstentions **5/5**, held-out retrieval **18/19**, structural citations **14/14**, judge faithfulness **2/32**. Binary judge дав 17/20 pass, але його calibration agreement **11/14** нижче порога; це не 85% людськи підтвердженої правильності. Не пройдено **шість quality thresholds**, gold і пороги незмінні. API charge $0; compute monetary cost не виміряна.

[Повні метрики, retrieval comparison, три фактичні помилки, provenance та висновки](HW2_REMOTE_RUNS.md). Технічне execution виправлено; повнота відповідей і надійність judge потребують подальшої роботи на development/calibration. Повторно схвалювати наявні gold labels не потрібно. Історичні pending-нотатки вище описують стан на момент відповідних етапів.

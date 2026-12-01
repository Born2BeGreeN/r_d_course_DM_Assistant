# Homework 1: Adventure Assistant — звіт про Structured Extraction Service

**Стан експерименту: завершено.** Збережено всі **240 унікальних початкових виконань**: дві моделі × два extraction prompts × два sampling settings × ті самі 30 inputs. Із них **229 відповідей пройшли фінальну schema validation, 11 — failed**; missing/skipped немає. Завершеність матриці не означає правильність усіх карток. Джерела чисел: [фінальна evaluation](results/evaluations/hw1_final_20261101/summary.json), [підсумок експерименту](results/final/hw1_20261101/summary.json) і [перевірка цілісності](results/final/hw1_20261101/final_integrity.json).

Ця редакція спирається лише на збережені артефакти. Нових model calls, модельних вимірювань або виправлень даних/labels для звіту не виконувалося.

## 1. Задача і користувач

Adventure Assistant допомагає Dungeon Master готувати настільну RPG-сесію: знаходити в документах пригоди назву, рекомендований рівень, зав'язку, NPC, місця, небезпеки й нагороди та подавати їх як перевірювану JSON-картку. Цільовий користувач — майстер, який працює з довгими PDF, сценами та encounter-матеріалами й потребує швидкого огляду без вигаданих фактів. HW1 реалізує тільки Structured Extraction Service; RAG, UI, deployment, агенти й fine-tuning до цього експерименту не входять. Обсяг курсу зафіксовано в [HW1_REQUIREMENTS.md](docs/HW1_REQUIREMENTS.md).

## 2. Джерела, корпус і підготовка

За [inventory](data/preparation_inventory.json) оброблено **40 оригінальних PDF, 680 фізичних сторінок**. Це локально надані документи, а не автоматично зібрана веб-вибірка. Після тридокументного [пілоту](data/preparation_pilot.json) підготовлено решту 37 PDF та відібрано **30 непорожніх inputs із 30 різних PDF**. Межі збережено в [selection](data/selection.json) та [активному manifest](data/ocr_revisions/windows-v1/manifest.jsonl).

Приклади фактичних джерел; посилання ведуть на саме той текст, який отримували моделі:

| Оригінальний PDF | Відібраний вхід / фізичні PDF-сторінки |
|---|---|
| `1009230-TombIronKings_v2.2_SP.pdf` | [іспаномовний Tomb of the Iron King](data/texts/pdf_09543af12d2426e814f5_p005-015.txt), 5–15 |
| `1699260-Murder_in_Redwater.pdf` | [Murder in Redwater](data/texts/pdf_ed1f6f3fe3a8590a550a_p001-006.txt), 1–6 |
| `3069515-Una_Notte_da_Grifoni.pdf` | [Una Notte da Grifoni](data/texts/pdf_7a2ed7e7a7d2d48c4045_p002-008.txt), 2–8 |
| `914584-Witchlight_Beer_Festival.pdf` | [Witchlight Beer Festival](data/texts/pdf_5dcfc61ef86267e75e59_p001-007.txt), 1–7 |
| `2324173-adventures_daycare.pdf` | [Adventures Daycare](data/texts/pdf_5e5c8a49a5768666500a_p001-011.txt), 1–11 |

12 inputs містять увесь текстовий шар наданого PDF; ще 6 — завершену основну сюжетну секцію; інші 12 — opening acts, сцени чи тематичні розділи з контекстом. Фрагменти не називаються незалежними PDF або повними пригодами. Серед документів є також encounter/toolkit та видавничий excerpt. Діапазон довжин активних inputs — **6 436–31 333 символи**, разом 540 132 символи з page markers. Це символи, не model tokens. Розподіл — **10 golden / 3 development / 17 corpus**; споріднені матеріали групувалися перед split, синтетичних variants немає. Відбір curated, не випадковий; правила й прогалини описано в [DATA_PREPARATION.md](docs/DATA_PREPARATION.md).

Основний extractor — **pypdf 6.21.2**, який читає текстовий шар, **не виконує OCR**. Оригінали не змінювалися. Кандидати зберігалися окремо, зі стабільним `document_id` на основі SHA-256 PDF, hashes і маркерами `[PDF_PAGE=N]`, де N — 1-based фізична сторінка. Сегментація й окремі символьні slices зафіксовані без переказу чи домислювання тексту. Додавання іншого PDF не перенумеровує документи.

Природні дефекти: порожні обкладинки/карти, колонки зі складним порядком читання, перенос слів, розбиті ініціали, повторені заголовки, private-use glyphs і NUL усередині слова. У [diagnostics](data/preparation_diagnostics.json) є 15 сторінок із порожнім текстовим шаром, 20 OCR-review targets, 97 flags повторюваного тексту та 454 flags можливих column resets. Категорії перетинаються; це евристичні сигнали, а не 454 доведені дефекти. Нуль exceptions вилучення не доводить безпомилковість тексту.

Окремий локальний fallback використовував **Windows.Media.Ocr 10.0.19041.4355** і Windows.Data.Pdf; доступні OCR-мови `en-US`/`ru`, італійська capability була відсутня. На 19 із 20 позначених сторінок виконано recognition: 18 outputs непорожні, один порожній; непорожність не прирівнювалася до правильності. До inputs прийнято лише 20 рядків текстового блока Storm of Stonekin, PDF p.6, після OCR/source comparison асистентом; це не ручна golden-анотація користувача. Змінено один corpus input `pdf_f8d409ea73d3cc0d9ed4_p004-007`, а не golden labels; інші 29 inputs залишилися незмінними. Решта 19 сторінок — unresolved, прийнята сторінка — partial_unresolved через інші неперевірені map labels. Повні докази: [OCR_FALLBACK.md](docs/OCR_FALLBACK.md), [OCR batch](data/ocr_batch.json), [review](data/ocr_review.json), [активний pointer](data/active_dataset.json) та [OCR revision validation](data/ocr_revisions/windows-v1/validation.json). Старий pointer має історичний статус `prepared_not_evaluation_frozen`; фактичне заморожування експерименту визначає наступний snapshot.

На обох adapters використано ті самі finalized inputs із [frozen evaluation snapshot](data/evaluation_snapshots/hw1_2026-10-31_b69c493a71b2/snapshot.json). `source_url` у 30 manifest rows невідомий; 22 записи мають author, частина лише з PDF metadata. Для 11 джерел збережено publication notice Community Content Agreement, що не доводить право на перепоширення. URL завантаження та ліцензії не вигадувалися.

## 3. Golden set, схема та правила оцінювання

**Десять golden examples мають `reviewed_by: Roman`, `status: reviewed`**, annotation/input/schema hashes у [annotation_status.json](data/annotation_status.json). IDs і splits наведено в [splits.json](data/splits.json); точні десять labels, hashes та source references — у [snapshot](data/evaluation_snapshots/hw1_2026-10-31_b69c493a71b2/snapshot.json), самі картки — у [data/golden](data/golden/). Це вручну reviewed дані за зафіксованим workflow; model outputs не підмінювали golden. Review stamps і структурна валідація самі по собі не доводять семантичну узгодженість кожного label.

[Спільна JSON Schema](docs/adventure_card.schema.json) із [Pydantic v2](src/schema.py) вимагає всі вісім ключів і забороняє додаткові властивості на обох object levels:

| Ключ | Тип і зміст |
|---|---|
| `title` | string або null; явна назва пригоди |
| `language` | enum: `en`, `uk`, `mixed`, `other`, `unknown` |
| `recommended_level` | string або null; тільки прямо зазначений рівень персонажів цієї пригоди/сцени |
| `hook` | string або null; перше придатне завершене source sentence, до 40 whitespace-слів |
| `npcs` | список `{name: string, role: string|null}`; обидва ключі обов'язкові |
| `locations` | список source phrases місць і кімнат |
| `threats` | список явно підтверджених поточних небезпек із необхідними умовами |
| `rewards` | список обіцяних/отримуваних переваг або discoverable loot |

[Annotation guide](docs/ANNOTATION_GUIDE.md) вимагає оригінальних імен, spelling і мови джерела, коротких буквальних фраз, null/[] за відсутності інформації та локального evidence для aliases. Named animals/offstage actors можуть бути NPC; автори, анонімні групи й reference-only cameos — ні. NPC/spell levels, CR, вік або рівень іншої атракції не визначають party level. Невидимий моделям текст PDF-зображення не використовується для доповнення label. Provenance, execution metadata й evidence notes перебувають поза карткою.

[Evaluator](src/evaluate.py) працює офлайн. Зафіксовані правила `hw1-exact-fields-v1`: строки — лише whitespace collapse і casefold; punctuation/діакритика значущі; списки — рівність повних множин незалежно від порядку; NPC — множини normalized name/role pairs; enum і null — exact. Часткового кредиту немає. Failed extraction має **всі 8 полів incorrect**, зокрема за порожнього golden. Missing/skipped не вилучаються зі знаменника.

Field accuracy має denominator 10; mean — correct/80. Populated accuracy виключає лише null, [] та порожній рядок golden, тому denominator тут **62**. First-pass/final validity обчислено на всіх 30 texts; first-pass означає initial logical generation після можливого transport retry, до schema repair. Latency включає retries, waits і repairs; p50/p95 — **linear interpolation `h=(n−1)p`, Hyndman–Fan type 7**. Порожня вибірка failures не має percentile; unknown durations не замінюються нулем. Деталі: [EVALUATION.md](docs/EVALUATION.md).

## 4. Моделі, prompts, runtime та виконання

| Компонент | Зафіксована конфігурація / evidence |
|---|---|
| Provider | requested `gpt-4o-mini`; усі збережені returned model IDs — `gpt-4o-mini-2024-07-18`; OpenAI Responses API, strict JSON Schema, SDK retries=0 |
| Local | `qwen2.5:3b`, returned `qwen2.5:3b`; Ollama **0.40.13**, **3.1B Q4_K_M**, digest `357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b`; configured/loaded context **8192**, native model metadata **32768** |
| Середовище | Windows 10 build 19045; Python **3.12.15**, Pydantic **2.14.1**, OpenAI SDK **3.42.0**, httpx **0.28.1**, SDK httpx2 **2.16.0** |
| Hardware inventory перед v2 | Intel Core i7-12700H, 14 cores / 20 threads; RAM 16 782 049 280 bytes (~15.63 GiB); NVIDIA RTX 3050 Ti Laptop GPU та Intel Iris Xe. Inventory не є виміром GPU utilization чи energy |
| Sampling A / B | A: temperature **0.2**, top_p **0.9**; B: temperature **0.8**, top_p **0.9** |
| Limits | provider/local timeout **60/180 s**, logical-request deadline **150/390 s**; output cap **2048 tokens**, Retry-After bound **30 s**, default retry delay **1 s** |
| Retry/repair | максимум один transport retry на generation або repair; максимум один schema-repair request; максимум **4 actual attempts** на document/configuration; приховані SDK/HTTP retries вимкнені |

Джерела таблиці: [config.json](config.json), [experiment metadata](results/final/hw1_20261101/experiment_metadata.json), [hardware inventory](results/final/hw1_20261101/hardware_verified.json) та [returned IDs audit](results/final/hw1_20261101/final_integrity.json). Наявність GPU не доводить однакове його завантаження чи що кожен запит виконувався саме на ньому. Фоновий load, енергія та грошова ціна hardware/runtime не вимірювалися.

[V1](prompts/v1.txt) — source-only baseline, 449 слів. [V2](prompts/v2.txt) — 668 слів: локальна перевірка evidence, scope рівня, повне source sentence для hook, coverage named actors/rooms, deduplication і qualifiers. За [changelog](prompts/CHANGELOG.md), v2 створено лише на трьох designated development texts і їхніх v1 results, без golden answers. [Repair v1](prompts/repair_v1.txt) незмінно спільний для обох extraction versions і не рахується другою extraction version.

До validation зберігалися raw response та usage; repair мав би отримати source, invalid answer і validation errors із тією самою schema. Фактично в матриці **repairs=0**. Новий v2 run використав ту саму generation code/runtime/settings protocol, що й checkpoint: **120 matching v1 records reused, 120 missing v2 виконано**. Мітки часу не оновлювалися повторними calls, failures не перезапускалися заради кращих показників. Повні headers: [v1 run](results/runs/hw1_baseline_20261101_v1_ab/run.json), [v2 run](results/runs/hw1_final_20261101_v2_ab/run.json).

Перед фінальною evaluation виправлено тільки offline compatibility check для CRLF: hash сирого v2-файлу відрізняється від hash effective text після `Path.read_text` universal newline decoding. Надалі незалежно перевіряються і незмінні file bytes, і фактично submitted text. Generation code, prompts, labels і measurements не змінено; AST scoring functions незмінний. Старий checker і old/new hashes збережено в [audit виправлення](results/final/hw1_20261101/evaluator_compatibility_fix.json). Збережений [final integrity audit](results/final/hw1_20261101/final_integrity.json) фіксує **127 passed tests**; на цьому редакційному кроці їх повторно не запускали.

## 5. Вісім рядків результатів

У кожному рядку attempted=30, missing=0, skipped=0. `S/F` — schema-valid successes / failed terminal records; це не ручна оцінка фактичної правильності.

| Модель | Prompt / sampling | Attempted; S/F; missing/skipped | Mean field, % | Populated, % | First/final valid, % | p50 / p95, s | API estimate, USD | USD / 1000 attempted |
|---|---|---|---:|---:|---|---|---:|---:|
| gpt-4o-mini | v1 / A | 30; 30/0; 0/0 | 28.75 | 29.03 | 100/100 | 3.0155 / 5.3362 | 0.0333426 | 1.1114 |
| gpt-4o-mini | v1 / B | 30; 30/0; 0/0 | 28.75 | 29.03 | 100/100 | 2.8675 / 5.5623 | 0.0329436 | 1.0981 |
| gpt-4o-mini | v2 / A | 30; 30/0; 0/0 | 28.75 | 29.03 | 100/100 | 3.1090 / 5.3884 | 0.0349692 | 1.1656 |
| gpt-4o-mini | v2 / B | 30; 30/0; 0/0 | 30.00 | 30.65 | 100/100 | 3.0545 / 6.7486 | 0.0339906 | 1.1330 |
| qwen2.5:3b | v1 / A | 30; 27/3; 0/0 | 18.75 | 24.19 | 90/90 | 41.0545 / 165.5284 | 0 | 0 |
| qwen2.5:3b | v1 / B | 30; 28/2; 0/0 | 20.00 | 25.81 | 93.33/93.33 | 30.9295 / 79.5702 | 0 | 0 |
| qwen2.5:3b | v2 / A | 30; 27/3; 0/0 | 21.25 | 25.81 | 90/90 | 11.7035 / 51.8377 | 0 | 0 |
| qwen2.5:3b | v2 / B | 30; 27/3; 0/0 | 21.25 | 27.42 | 90/90 | 13.6170 / 68.9096 | 0 | 0 |

Точні unrounded values та denominators: [summary.json](results/evaluations/hw1_final_20261101/summary.json). Повний перелік source/result references і hashes: [240 records](results/final/hw1_20261101/matrix_records.jsonl).

### Точність кожного поля

[Машиночитана per-field таблиця — 64 рядки CSV](results/evaluations/hw1_final_20261101/field_metrics.csv). Нижче кожен відсоток означає correct/10, а не token/entity F1.

| Модель / prompt / sampling | title | language | recommended_level | hook | npcs | locations | threats | rewards |
|---|---:|---:|---:|---:|---:|---:|---:|---:|
| gpt-4o-mini / v1 / A | 60% | 100% | 20% | 0% | 0% | 10% | 10% | 30% |
| gpt-4o-mini / v1 / B | 60% | 100% | 20% | 0% | 0% | 10% | 10% | 30% |
| gpt-4o-mini / v2 / A | 60% | 100% | 20% | 0% | 0% | 10% | 10% | 30% |
| gpt-4o-mini / v2 / B | 60% | 100% | 30% | 0% | 0% | 10% | 10% | 30% |
| qwen2.5:3b / v1 / A | 60% | 90% | 0% | 0% | 0% | 0% | 0% | 0% |
| qwen2.5:3b / v1 / B | 50% | 80% | 20% | 0% | 0% | 0% | 0% | 10% |
| qwen2.5:3b / v2 / A | 60% | 90% | 10% | 0% | 0% | 0% | 0% | 10% |
| qwen2.5:3b / v2 / B | 60% | 90% | 10% | 0% | 0% | 0% | 0% | 10% |

Нуль для `npcs` означає відсутність повністю однакової множини name/role pairs, а не відсутність будь-яких правильно знайдених NPC. Аналогічно `hook=0%` — exact-match результат; це не доведення, що кожна відповідь позбавлена сюжетного змісту.

### Failures і latency

Усі **11 failures локальні**: 6 `context_window_saturated`, 1 `local_timeout`, 4 `output_truncated_or_limit_reached`. Їхні [result references](results/final/hw1_20261101/summary.json) та raw attempts збережено. У provider rows failures=0, тому failure-only percentiles не обчислюються.

| Local prompt / sampling | Success n; p50/p95, s | Failed n; p50/p95, s |
|---|---|---|
| v1 / A | 27; 39.8120 / 59.4612 | 3; 246.4370 / 351.4283 |
| v1 / B | 28; 30.0545 / 80.8046 | 2; 54.3120 / 61.6668 |
| v2 / A | 27; 10.8120 / 20.3353 | 3; 53.3290 / 86.7829 |
| v2 / B | 27; 13.1880 / 34.1485 | 3; 76.8130 / 81.5092 |

V2 змінив mean field match OpenAI A/B на +0/+1.25 процентного пункту, local A/B на +2.50/+1.25. Local B validity погіршилася на 3.33 pp. Зниження observed local p50 не є доведеним причинним ефектом prompt: порядок запусків і background hardware load не контролювалися. Provider v2 B має трохи більші latency/cost, ніж v1 B.

## 6. Calls, вартість і бюджет

Матриця: **240 initial executions + 3 transport retries = 243 actual call attempts**, schema repair requests=0. Із цих attempts 120 provider і 123 local. Окремо за історію homework є **4 auxiliary calls**: provider smoke 1, local smoke 1, local warm-ups 2; blocked smoke report має calls=0 і не є вимірюванням моделі. Разом — 247 actual attempts, з них **121 paid-provider attempt у ledger**; слово paid тут означає зовнішню тарифіковану категорію, а не підтверджений invoice debit. Розділення зафіксовано в [final integrity](results/final/hw1_20261101/final_integrity.json) і [auxiliary records](results/final/hw1_20261101/summary.json).

Збережений [pricing preflight](results/final/hw1_20261101/preflight.json) фіксує перевірку 01.11.2026: standard text rates GPT-4o Mini за 1M tokens — input **$0.15**, cached input **$0.075**, output **$0.60**. Це не Batch discount. Cached input є частиною input; reasoning/thinking не додається повторно поверх output; окремого thinking/cache-write тарифу для обраної моделі не заявлено. Профіль також зберігає історичну позначку deprecated; у реальних runs використано configured model без заміни. У цьому звіті ціни повторно онлайн не перевірялися.

Matrix tariff-equivalent estimate: **$0.1352460**. Сукупний homework ledger разом із provider smoke: **$0.1356978**; залишок USD 5 ліміту — **$4.8643022**. Відомий provider usage є для всіх external attempts, unknown external usage attempts=0, unsettled paid reservations=0. **Фактичні invoice/free-quota charges невідомі:** usage×tariff не доводить списання або безкоштовність. Application estimates/reservations не гарантують фінальний рахунок провайдера. Local API cost **$0**; hardware, energy та грошова вартість runtime **невідомі**, не нульові за припущенням.

Cost/1000 = сума external attempt estimates, включно з retries/repairs, поділена на attempted texts і помножена на 1000. За невідомого external usage total/per-1000 мали б лишатися unknown із separate subtotal/reservation; такі charges не підміняються нулем.

## 7. Чотири характерні, підтверджені джерелом помилки

Нижче наведено **чотири фактичні помилки щодо джерела й чинних правил**, а не лише довільні exact-match відмінності. Перші дві також мають manually reviewed golden expectations; для двох development cases expected виведено зі збереженого source і annotation rule, **це не нові golden annotations** і не додаткові вимірювання accuracy. Повні автоматичні розбіжності — у [disagreements.jsonl](results/evaluations/hw1_final_20261101/disagreements.jsonl).

1. **Неправильна мова.** Input `pdf_09543af12d2426e814f5_p005-015`, qwen2.5:3b/v2/A. Expected: `language="other"` у [golden](data/golden/pdf_09543af12d2426e814f5_p005-015.json); observed: `"en"` у [result](results/runs/hw1_final_20261101_v2_ab/jobs/610da290368aea215a9ef38c250d9c9520c83c0501b795ecdbca49bda61cd05c/result.json). **Source evidence:** [PDF p.5](data/texts/pdf_09543af12d2426e814f5_p005-015.txt) містить іспанську оповідь, зокрема «es una miniaventura introductoria para tres a cinco personajes»; англійська назва не змінює мову оповіді. **Гіпотеза, не доведена причина:** модель могла надмірно орієнтуватися на англійські назви/терміни.

2. **Пропущений сюжетно релевантний named actor.** Input `pdf_ed1f6f3fe3a8590a550a_p001-006`, gpt-4o-mini/v2/A. Expected: NPC `{"name":"Marcus Redwood","role":"merchant"}` у [golden](data/golden/pdf_ed1f6f3fe3a8590a550a_p001-006.json); observed: Marcus відсутній у [списку result](results/runs/hw1_final_20261101_v2_ab/jobs/5a5bad1af7ec618555a25d423b0e84600e354814909efe8c861ebc2b467d5d42/result.json). **Source evidence:** [PDF p.2, Summary](data/texts/pdf_ed1f6f3fe3a8590a550a_p001-006.txt) прямо називає «the wealthy merchant Marcus Redwood» і його смерть причиною розслідування. Offstage victim лишається центральною названою особою поточного сюжету. **Гіпотеза:** coverage могла обмежитися headings зі списками NPC; механізм уваги не вимірювався.

3. **Вигаданий party level замість явної рекомендації.** Development input `pdf_5e5c8a49a5768666500a_p001-011`, qwen2.5:3b/v1/A. Expected за source: `recommended_level="3rd-level"`; observed: `"party-level 1"` у [result](results/runs/hw1_baseline_20261101_v1_ab/jobs/200158f84134d52e9944cb073f0cada918319af059aa57f294c2a42f7a3e9736/result.json). **Source evidence:** [PDF p.4, PLAY AS A KID](data/texts/pdf_5e5c8a49a5768666500a_p001-011.txt): «Each player should create a regular 3rd-level character of any race and class.» **Гіпотеза:** змішування чисел із віком/stat blocks або default inference; причинний механізм не встановлено.

4. **Рівень згаданої атракції перенесено на пригоду.** Development input `pdf_5dcfc61ef86267e75e59_p001-007`, gpt-4o-mini/v1/A. Expected за scope rule: `recommended_level=null`; observed: `"1st level characters"` у [result](results/runs/hw1_baseline_20261101_v1_ab/jobs/ff26c9f549490d3adbb84b8aeb8774f0d0e29ab1982e25b886fb4bcc1229810b/result.json). **Source evidence:** [PDF p.1](data/texts/pdf_5dcfc61ef86267e75e59_p001-007.txt) прив'язує фразу «designed for 1st level characters» до Mystery Mine, тоді як [annotation guide](docs/ANNOTATION_GUIDE.md) прямо забороняє переносити цей level без явного зв'язку на весь фестиваль. **Спостережуване порушення:** втрачено scope рекомендації. **Гіпотеза:** близькість числової фрази до вступу сприйнято як загальну вимогу; це не доказ внутрішнього reasoning моделі.

Розбіжність на кшталт `"1-2"` проти `"level 1 - 2"` оцінюється як incorrect за frozen matching rule, але сама по собі не є доведеною фактичною помилкою; її не використано для штучного збільшення кількості прикладів.

## 8. Вибір конфігурації

Для наступного пілоту з людською перевіркою обираю **gpt-4o-mini / v2 / B (temperature=0.8, top_p=0.9)**: це найбільший mean field exact-match **30.00%**, populated accuracy **30.65%**, schema validity **100%**, p50/p95 **3.0545/6.7486 s**, тарифна оцінка **$1.1330 на 1000 attempted texts**. Порівняно з v1/B приріст лише **1.25 pp — один додатковий correct field із 80**, із трохи більшими latency та cost; local v2 має 21.25% mean і 90% validity, а нульовий local API тариф не враховує hardware/runtime. **Вибір на тих самих десяти golden examples є навчальним course experiment, не доказом загальної production performance чи статистичної переваги**; golden тут також використано для selection, тож незалежного фінального test set немає. Переглянути вибір слід після узгодження annotation policy та нової frozen revision, перевірки на більшій незалежній вибірці, зміни вимог до приватності/offline роботи, доступності/ціни моделі або runtime limits. Поточні labels, prompts і результати заднім числом не змінюються.

## 9. Обмеження та твердження для вашої фактичної перевірки

- **Мала й невипадкова вибірка.** Лише 10 golden і по одному результату на text/configuration; відсутні повторні runs, confidence intervals та незалежний test set. За збереженим preparation review переважає англійська: 28 inputs, один іспанський і один італійський. Репрезентативне mixed-language/українське покриття не підтверджене; missing-field coverage системно не виміряно.
- **Exact matching і annotation consistency.** Повні множини та буквальні фрази штрафують частково правильні відповіді. У незмінених reviewed labels `hook` має понад 40 whitespace-слів у п'яти IDs: `pdf_f72f9d30936a1f7366c8_p001-004` — 72, `pdf_fb44e1ed23f8853082fc_p001-005` — 59, `pdf_c6ba72f7dd1477ae00a7_p001-008` — 54, `pdf_6f9d4eb751a6671c2284_p001-006` — 82, `pdf_09543af12d2426e814f5_p005-015` — 44. Це перевірено підрахунком у saved JSON і суперечить чинному правилу ≤40; labels/метрики **не виправлялися**. Потрібен ваш review policy, а не автоматичний висновок, що всі hook outputs погані.
- **OCR і source fidelity.** Більшість flagged pages лишилася unresolved; не всі відсутні на text layer факти доступні моделі. Не виконано повного visual audit 680 сторінок. Pypdf reading-order flags можуть бути false positives. Не можна додавати невидимі source facts або приписувати будь-який mismatch саме OCR без доказу.
- **Failures і context/output limits.** Усі 11 failures включено; validity не доводить повне прочитання source. Silent server-side truncation загалом не виключено. Зміна context/output/timeout створила б інший protocol і потребує окремого порівняння.
- **Гроші й hardware.** Usage-based estimates відомі, actual invoice/free-quota charges, енергія та hardware amortization — ні. Hardware inventory знято перед v2, utilization/background load не виміряні; latency не слід переносити на інший комп'ютер чи видавати за чистий причинний ефект prompt.

**Що потребує вашого factual review:** (1) походження PDF, author metadata, фактичні download URLs, право передати матеріали ментору та якість 20 прийнятих OCR-рядків; (2) відповідність десяти review stamps вашій ручній перевірці та узгодження п'яти довгих golden hooks із guide, а також title/role policy; (3) чи репрезентують 30 curated inputs і ділянки PDF ваші реальні DM-сценарії; (4) provider invoice/free-quota списання — цього немає в saved usage; (5) чи є достатньою якість і human-review workflow для вашого застосування. Жоден із цих пунктів у звіті не подано як уже підтверджений вами факт.

## 10. Відтворюваність та посилання

Повторний аналіз лише збережених measurements, із новим output directory за замовчуванням:

```powershell
uv run python -m src.evaluate --run results/runs/hw1_baseline_20261101_v1_ab --run results/runs/hw1_final_20261101_v2_ab
```

Основні артефакти: [eight-row JSON](results/evaluations/hw1_final_20261101/summary.json), [field_metrics.csv](results/evaluations/hw1_final_20261101/field_metrics.csv), [disagreements](results/evaluations/hw1_final_20261101/disagreements.jsonl), [experiment/hardware metadata](results/final/hw1_20261101/experiment_metadata.json), [matrix records із hashes](results/final/hw1_20261101/matrix_records.jsonl), [baseline checkpoint](docs/HW1_BASELINE_CHECKPOINT.md), [progress](docs/PROGRESS.md).

Історичний `report_sha256` у final_integrity.json належить редакції REPORT на момент завершення експерименту, а не цій пізнішій редакційній версії. Аудит і raw results не переписувалися, щоб узгодити їх із новим текстом звіту.


---

<a id="hw2-report"></a>

# Homework 2: RAG із цитатами та перевіркою якості · 30.11.2026

**Підсумок: реалізація й локальне demo працюють, але фінальний quality gate не пройдено.** Held-out run `20261130T095555Z_414dbecb` обробив усі 20 питань, завершив scoring лише для 19/20 та повернув **exit 2, incomplete**. Це не успішна здача CI й не доведена фінальна RAG-якість. Людські labels не змінено для поліпшення оцінок. Попередній HW1-звіт вище та його історичні артефакти збережено.

## HW2.1. Дані, архітектура й відтворення

Корпус для індексації: **30 повних publisher PDFs + 3 логічні авторські HTML-нотатки**, разом **33 логічні документи / 34 редакції / 949 чанків**. Lantern Quay 1.0/2.0 — дві редакції одного документа, не два незалежні джерела. Два додаткові Markdown inputs інвентаризовано, але вони не входять до PDF/HTML індексу. Права на старі HW1 PDF не припускали: 30 таких джерел виключено зі статусом public_rights_unverified. HW1 excerpts та AdventureCard predictions не використовуються як повні PDF або source truth.

Джерела мають verified locators/hashes і provenance: [sources](data/hw2/sources.jsonl), [manifest](data/hw2/manifest.jsonl), [chunks](data/hw2/chunks.jsonl), [coverage](results/hw2/corpus_v2_20261129/source_coverage.json). Publisher inputs відтворюються downloader із checksum; approved HTML — у Git-пакеті. Невідомі ліцензії/URL залишаються невідомими. Авторські нотатки створені з допомогою AI та справді переглянуті власником; це не видавничі документи. На новій збірці старі 943 чанки незмінні, додано шість versioned chunks; raw і normalized hashes окремі, aliases зберігаються. [Promotion receipt](results/hw2/corpus_v2_20261129/promotion.json).

Обрано section/room-first `section-v1`: ~300 tokens, overlap 40 для oversized sections, E5 limit 512 із prefix/special tokens. Структура, списки, таблиці й source order зберігаються де відновлювані; неоднозначні колонки/таблиці та unreadable scans позначаються, не домислюються. [Порівняння chunking](results/hw2/corpus_v2_20261129/chunking_comparison.json) і [README quickstart](README.md#hw2-quickstart) пояснюють виграш у цілісності блоків та ціну дрібніших чанків.

Пошук: persistent embedded Qdrant + BM25; `intfloat/multilingual-e5-small` revision `614241f622f53c4eeff9890bdc4f31cfecc418b3`, правильні `query: ` / `passage: ` prefixes; multilingual CrossEncoder `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1`, revision `1427fd652930e4ba29e8149678df786c240d8825`. CPU ONNX weights перевіряються SHA-256. RRF — fusion, справжній другий етап — CrossEncoder на pool=20, top_k=5. Індекс `9bc57fcd186681ed38f61639c66d63e7a501c67451606c77860560c8ac000ff4`, [strategy](results/hw2/corpus_v2_20261129/selected_strategy.json). Exact document/group/type/version filters застосовуються до обох гілок перед top-k; явно названа редакція має пріоритет, без неї current визначається metadata supersession, не назвою файла. [13 перевірок scope](results/hw2/corpus_v2_20261129/version_checks.json).

Answerer: локальний `qwen2.5:3b`, Ollama 0.40.13, digest `357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b`; [answer_v4](prompts/hw2/answer_v4.txt), [verify_v3](prompts/hw2/verify_v3.txt), [changelog](prompts/hw2/RAG_CHANGELOG.md). Витягові claims мовою джерела, українське оформлення; довільний переказ вимкнений після development-помилки. Packer резервує 8192 context, evidence cap 2000, output 768 та 512 framing; консервативна оцінка UTF-8 bytes і фактична telemetry фіксуються в logs. Генератор бачить тільки runtime question/user scope та packed chunks; gold приєднується evaluator після генерації. Span/ID checks не вважаються доказом entailment.

## HW2.2. Порівняння retrieval

Поточна локальна перевірка `ci_validation_20261130`: 12 справді reviewed development questions, 19 distinct required evidence units, усі режими k=5 і ті самі scopes/chunks. Overlapping alternatives — один факт. [Повні ranks, locators і latency](results/hw2/ci_validation_20261130/retrieval.json). Це нові реальні queries, не старі відповіді. [Початковий checkpoint 20261125](results/hw2/checkpoint_20261125/report.json) збережено окремо.

| Режим | Знайдено units | Macro Recall@5, N=12 | Macro MRR@5, N=12 | Mean latency/query |
|---|---:|---:|---:|---:|
| dense_only | 19/19 | 1,0000 | 0,7569 | 0,322 с |
| hybrid BM25+dense RRF | 19/19 | 1,0000 | 0,6764 | 0,300 с |
| hybrid_rerank | 19/19 | 1,0000 | 0,8472 | 0,718 с |

Hybrid без reranker **не покращив** recall і погіршив MRR проти dense. Reranker покращив MRR, але не recall, і збільшив latency. Збережено раніше обраний hybrid_rerank, не налаштовано його за held-out outcomes. Релевантність/abstention cutoff не калібровано: development retrieval набір містить лише answerable питання.

## HW2.3. Фінальний held-out результат і знаменники

20 reviewed records: 12 ordinary, 4 trap, 4 no_answer; незалежна answerability **15 answerable / 5 unanswerable**. Остаточний ans16 схвалений 30.11.2026, решта 19 — 28.11.2026. [Dataset freeze](evals/hw2/answers/freeze.json), SHA-256 `40dbe4136938bd8656341aed9d1055ae9846256117bc17333420f28d3ae4e497`. [Run 20261130T095555Z_414dbecb](results/hw2/e2e_v2/20261130T095555Z_414dbecb/report.json), [пояснення/покомпонентні результати](docs/HW2_FINAL_RUN_20261130.md), [offline consistency](results/hw2/e2e_v2/20261130T095555Z_414dbecb/offline_consistency.json).

| Показник | Чисельник / знаменник | Значення | Поріг |
|---|---:|---:|---:|
| Generation records | 20/20 | 100% | 20 |
| Повністю завершений scoring | 19/20 | 95% | 20 |
| Binary semantic answer quality | 7/20 | 35% | ≥80% |
| Essential fact/alias matches | 2/19 required facts | 10,53% | ≥80% |
| Очікувані document/section/page-or-anchor citations | 4/19 required facts | 21,05% | ≥90% |
| Retrieval required-fact recall@5 | 18/19 | 94,74% | ≥90% |
| Answerable coverage | 3/15 | 20% | ≥80% |
| Правильні відмови | 5/5 unanswerable | 100% | ≥80% |
| Неправильні відмови без execution error | 9/15 answerable | 60% | ≤20% |
| Faithfulness успішно assessed atomic claims | 1/6 | 16,67% | ≥90% |
| Structural citation validity | 3/3 emitted citations | 100% | 100% |
| Answer execution errors | 3/20 records | 15% | 0 |
| Judge eval errors | 1/20 records | 5% | 0 |

Faithfulness оцінено тільки на шести успішно розібраних атомах; це не 1/20 і не оцінка порожніх відповідей. Порожня відповідь має null faithfulness, не perfect score. Literal aliases можуть пропускати перефразування або хибно приймати заперечення; semantic correctness вимірюється окремо суддею. Structural validity 3/3 стосується лише трьох виданих цитат і не доводить повноту чи підтримку. Помилки не зараховані як правильні відмови; завжди відмовлятися недостатньо для проходження coverage/facts/quality.

Окремо провалено **шість quality thresholds** і completeness/error gate (19/20 scoring, 3 answer errors, 1 judge error). Числові [thresholds_v1](evals/hw2/policies/thresholds_v1.json) обрано до першого held-out outcome і не знижено. Тест уже використано: майбутнє налаштування за його помилками позбавить повторний прогін статусу нової незалежної перевірки.

## HW2.4. Калібрування judge

14 реальних calibration answers із заповненими власником verdicts; human labels не передавались у judge prompt. `binary_v2` на тому самому наборі дав **12 однакових binary verdicts / 14 = 85,71%**, eval_error=0. [Run 20261128T134311Z_f30f85f6](results/hw2/calibration_v2/20261128T134311Z_f30f85f6/report.json), [human reviews](evals/hw2/judge_calibration/human_reviews.json).

| Людина \ Judge | pass | fail |
|---|---:|---:|
| pass | 4 | 2 |
| fail | 0 | 8 |

Розбіжності `cal_missing` та `cal_wrong_scope`: judge помилково відхилив обидві правильні відмови. Рубрика: повна правильна grounded відповідь або виправдана відмова — pass; неповнота, неправдиві/непідтверджені факти, неправильна відмова — fail. Попередній v1 мав 2/14 agreement та 10 eval_error; його не приховано. v2 розроблено після аналізу v1, тому 12/14 — tuning/resubstitution, **не незалежна валідація**. N=14 малий; always-fail отримав би 8/14. Answerer і judge — той самий qwen2.5:3b, можливі корельовані помилки. Semantic faithfulness використовує окремі versioned atomic_v1/faithfulness_v1 prompts; malformed verdict — eval_error, не pass.

## HW2.5. П’ять фактичних помилок

1. **ans01 — evidence втрачено під час packing.** Очікувалося «метал стає блискучим, але крихким», спостерігалася відмова `model_abstained`. Доказ: “Metal is left gleaming but brittle.”, trilemma_56, THE CAUSTIC WATER, PDF p.2, `chunk_780f267111a39d7077c966a3`. Чанк був у retrieval top-5, але packer пропустив його з `evidence_cap` (proposed bound 2457 > 2000). [Точний log 095608Z_74df28cd](results/hw2/answers/20261130T095608Z_74df28cd.json). Ймовірна причина — жадібний порядок packing та завеликий overhead консервативного byte bound; не можна вимагати від answerer знання непереданого evidence.
2. **ans05 — збій judge atomization.** Очікувалося: undead спершу має заплатити Agalem монету. Відповідь дослівно навела потрібне правило разом із заголовком Toll Keeper’s Chain, PDF p.2, `chunk_7f61b486b882c75976d732dd`; проте judge повернув atom, який не є ordered verbatim substring, і faithfulness не завершено. [Answer log 095650Z_aed4b79b](results/hw2/answers/20261130T095650Z_aed4b79b.json), judge trace у повному E2E report. Ймовірна причина — переформулювання/неповне розбиття заголовка й речення малим judge; це failure оцінювача, не автоматичний доказ хибності відповіді.
3. **ans08 — span не належить cited chunk.** Очікувалося «вага одного яблука»; “A ghost can move an apple’s weight once per round.”, trilemma_46, GHOST LAWS, PDF p.1, `chunk_1c73e3b4f4ae5a3303caf44a`. Evidence був packed, але запропонований span не пройшов точну перевірку; спостерігалася відмова з `Supporting span absent from cited chunk`. [Log 095734Z_95096986](results/hw2/answers/20261130T095734Z_95096986.json). Ймовірна причина — неточне копіювання/вибір span моделлю. Це execution error, не правильна відмова.
4. **ans10 — невідповідна кількість verifier verdicts.** Очікувалося зникнення іскри: “Stepping into any room out of order makes one’s spark disappear.”, trilemma_24, Unto Each Room, A Number, PDF p.1, `chunk_fe645bc5431d4867a74e012e`. Evidence був packed; спостерігалася відмова через `Semantic verdict count mismatch`. [Log 095837Z_7d4a027b](results/hw2/answers/20261130T095837Z_7d4a027b.json). Ймовірна причина — малий verifier не виконав контракт один verdict на claim; guard коректно відхилив результат, але користувач не отримав відповідь.
5. **ans16 — коректна версія, неповний факт.** Очікувалася одна бурштинова лампа, дві сині — застаріле правило. Чинний HTML 2.0, Night signal, `#night-signal`, `chunk_a370505aa2bc3935cdcf0dee` був packed. Answerer навів лише “Two blue lamps no longer authorize departure.” і пропустив “one amber lamp”. [Log 095958Z_99c3a309](results/hw2/answers/20261130T095958Z_99c3a309.json). Ймовірна причина — вибір відволікальної частини питання замість повного потрібного факту; version scope тут спрацював. Еталон не змінено.

## HW2.6. Покращення, обмеження, витрати та готовність

Наступні експерименти — лише на development/calibration: packer із tokenizer-aware бюджетом та перевіркою збереження потрібних фактів; окрема перевірка повноти multi-fact відповіді; schema-constrained atomic judge з перевіреним alignment; нові ручні calibration приклади відмов і незалежна оцінка judge іншою моделлю; аналіз дрібних section chunks та latency. Після changes потрібні нові protocol/prompt versions, а не перезапис старих runs або labels.

Обмеження: невеликий curated corpus і 12/20 питань, extraction/layout flags, не всі spans семантично перевірені людиною, штучний version trap із прозорим авторством, надконсервативний byte budget, витягові англійські claims, спільна модель judge/answerer, низьке покриття відповідей. Passage overlap і aliases не рахуються новими фактами; document_id точніший за adventure_group. Corpus мінімум виконано, але якість фінальних відповідей й незалежність калібрування залишаються проблемами.

Held-out run: **317,39 с**, 26 answer-path calls (включно з verifier), **18 521 input / 1 338 output tokens**; 29 evaluator/judge calls, **27 650 / 1 342 tokens**. Calibration v2: **55,54 с**, 14 judge calls, **17 286 / 452 tokens**. Зовнішня API-плата **$0**; compute, електрика й обладнання не безкоштовні та в грошах не виміряні. **Платного HW2 answer profile не вимірювали**, тому ціни за 1000 paid RAG questions немає; HW1 extraction costs не переносяться на RAG. Embedding — окремий локальний CPU build; його грошову вартість не виміряно.

Post-setup demo `uv run --project hw2 --locked python -m hw2 demo` реально пройшло 30.11: «The square beside the ledger entry means freight» із цитатою `chunk_c347c9b872119b746e2e133b`, [run 20261130T161743Z_bedd7789](results/hw2/answers/20261130T161743Z_bedd7789.json). Це smoke, не заміна held-out оцінки. [45 поточних offline tests, HW1 archived review та clean-start перевірка](docs/HW2_SUBMISSION.md).

[Workflow](.github/workflows/hw2-evals.yml) має read-only permissions, push/PR, pinned CPU models, real retrieval та повний E2E, failure artifacts і nonzero threshold gate. Негативна disposable перевірка підтвердила exit 1/2; числові пороги незмінні. **GitHub Actions run pending**, remote status/URL немає; локальні перевірки не видаються за remote green. [CI передумови](docs/HW2_CI.md), [submission checklist на 40 балів і точні git-команди](docs/HW2_SUBMISSION.md). Оцінку балів призначає викладач; checklist не є самоприсвоєним 40/40. Visibility і повідомлення курсу не змінювалися.


# HW2: перевірені GitHub Actions runs

Оновлення 01.12.2026. Цей журнал відокремлює фактично спостережені remote runs від локальних вимірювань. Попередні результати не перезаписуються; artifacts архівуються оригінальними JSON bytes із SHA-256 та GitHub provenance.

## Поточний runtime

Commit **`78362c2dc909eda457cf2fed0343c60bf2c46865`**, гілка `hw2-rag-evals`: answer_v8, protocol/freeze v4, binary_v3, boundaries_v2/faithfulness_v1. Normal commit/push містив 129 перевірених HW2-файлів; видалення старих PDF, сторонні зміни, keys, weights та index binaries не включалися. Перед push пройшли 74 offline tests, frozen-hash/review/corpus preflight і точне порівняння staged bytes з перевіреними файлами.

[Run 46543571118](https://github.com/Born2BeGreeN/r_d_course_DM_Assistant/actions/runs/46543571118), event `push`, attempt 1: **completed / failure**. Спостережений інтервал 01.12.2026 00:14:42–00:56:26 UTC (02:14:42–02:56:26 Київ). Clean runner виконав поточні retrieval, generation і judge calls; це не reuse старих відповідей. Setup та upload artifacts успішні; quality gate завершився **grade_failed / exit 1**, infrastructure failures відсутні.

[Повний report v4](results/hw2/e2e_v4/20261201T001806Z_f44f099a/report.json), [provenance](results/hw2/remote/46543571118/provenance.json), [offline consistency](results/hw2/remote/46543571118/consistency.json), [gate](results/hw2/remote/46543571118/gate.json). Artifact `15440351528`: 756 726 bytes; SHA-256 zip звірено з GitHub API. Оригінальні JSON і 20 answer traces архівовано без переписування; посилання report ведуть до збережених файлів.

## Остаточні remote метрики v4

| Перевірка | Результат | Поріг / висновок |
|---|---:|---|
| Generated / scored | 20/20 / 20/20 | Повне виконання |
| Answer / judge errors | 0 / 0 | Infrastructure failures: 0 |
| Binary answer quality | 17/20 = 85% | ≥80%; ненадійний judge, не human accuracy |
| Essential facts | 7/19 = 36,84% | **FAIL**, ≥80% |
| Expected citation coverage | 11/19 = 57,89% | **FAIL**, ≥90% |
| Held-out retrieval evidence units | 18/19 = 94,74% | ≥90% |
| Answerable coverage | 11/15 = 73,33% | **FAIL**, ≥80% |
| Wrong abstentions | 4/15 = 26,67% | **FAIL**, ≤20% |
| Correct abstentions | 5/5 = 100% | ≥80% |
| Supported / assessed claims | 2/32 = 6,25% | **FAIL**, ≥90%; оцінка judge |
| Structural citation validity | 14/14 = 100% | Не доводить semantic support |
| Calibration agreement | 11/14 = 78,57% | **FAIL**, ≥80% |

Отже, **шість quality failures**, без infrastructure failures. Порожні відповіді не отримують perfect faithfulness. Denominator facts рахує різні потрібні факти; overlapping chunks не подвоюються. Calibration — на попередніх 14 справжніх відповідях із незмінними людськими verdicts: human pass / judge pass 6, human pass / judge fail 0, human fail / judge pass 3, human fail / judge fail 5. Disagreements: `cal_dev02`, `cal_dev04`, `cal_dev11`. Binary_v3 використовує rubric binary_v2; answerer і judge — той самий Qwen2.5:3b, що створює спільний bias. Це слабке calibration, не незалежне підтвердження 85% якості.

### Retrieval на 12 development questions

[Current-code retrieval report](results/hw2/remote/46543571118/retrieval.json), однакові corpus, filters, k=5; 36 запитів:

| Режим | Macro Recall@5 | Evidence units | MRR@5 | Mean latency, с |
|---|---:|---:|---:|---:|
| dense_only | 1,0000 | 19/19 | 0,8125 | 0,3503 |
| hybrid | 1,0000 | 19/19 | 0,7667 | 0,2687 |
| hybrid_rerank | 1,0000 | 19/19 | 0,8472 | 0,9107 |

Hybrid погіршує MRR порівняно з dense_only; reranker дає найкращий MRR ціною більшої latency. Обраний hybrid_rerank не гарантує повної відповіді: retrieval 18/19 на held-out співіснує з facts 7/19.

### Три фактичні помилки

1. **ans01** — очікується блискучий, але крихкий метал; фактично відмова, facts 0/1. Доказ: The Terrible Salt, PDF p.2, `THE CAUSTIC WATER`, `chunk_780f267111a39d7077c966a3`, «Metal is left gleaming but brittle.» є в supplied context. [Trace](results/hw2/answers/20261201T001919Z_52a72bf2.json) має `Semantic verifier rejected all claims`: імовірна надмірна відмова semantic verifier, не retrieval miss. Binary judge помилково дав pass і описав цитату, якої у відповіді немає.
2. **ans04** — очікується походження Pasma з Grinvolt і харчування міллю та дощовою водою; відповідь містить лише харчування, facts 1/2. Доказ: The Thwarted Course, PDF p.2, `Pasma, Escapee`, `chunk_7b1aab1006c0628a5419d9ea`. [Trace](results/hw2/answers/20261201T002606Z_97abdb7e.json). Імовірна втрата одного компонента багаточастинного питання під час selection/verification; обидва факти належать одному chunk. Judge пропустив неповноту.
3. **ans14** — очікується виправлення хибної передумови: Grenna — маріонетка, пришита до стіни. Відповідь цитує лише речі в кімнаті, facts 0/1. Доказ: The Thwarted Course, PDF p.1, `Grenna’s Shop`, `chunk_da1587138f53006d2d0bd871`. [Trace](results/hw2/answers/20261201T004509Z_4d929528.json). Правильний chunk із нерелевантним реченням: імовірний збій вибору answer span; structural citation pass не дорівнює правильній відповіді. Binary judge знову дав pass.

### Відтворюваність, витрати й висновки

Індекс `9bc57fcd186681ed38f61639c66d63e7a501c67451606c77860560c8ac000ff4`: **33 logical documents, 34 editions, 949 chunks**, PDF+HTML. Inventory містить також два Markdown inputs поза цим frozen index: його 35 documents не слід подавати як indexed count. Model `qwen2.5:3b`, digest `357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b`, Ollama 0.40.13. Profile, fingerprints і service version збережені поруч із provenance.

E2E wall time **2294,27 с**; 97 answer-path calls (75 674 input / 7 170 output tokens), 66 judge calls (39 025 / 3 679). External API charge **$0**, compute monetary cost не виміряна; платний профіль не оцінювали. Workflow загалом тривав близько 41 хв 44 с; це інший інтервал, ніж E2E.

Перехід із попереднього remote: scored **16→20**, answer errors **5→0**, judge errors **4→0**. Це підтверджує виправлення execution; quality gate залишається червоним. Facts 6/19→7/19 і coverage 5/15→11/15 — спостережені різниці, не контрольований доказ впливу лише packing. Faithfulness 2/6→2/32 має інший набір оцінених claims і змінені prompts; не можна трактувати це як ізольовану регресію семантики.

Наступна робота — на development/calibration: перевірити false rejections verifier, покриття всіх частин питання та релевантність selected spans; незалежно покращити judge і перевірити його на нових людських verdicts. Held-out уже спостережений: для незалежного підтвердження подальшого tuning знадобиться новий test set. Не змінювати ці gold labels і не знижувати thresholds. Документаційний follow-up commit не змінює виміряний runtime; його автоматичний Actions run має окремий статус.

## Попередні remote результати

- [46467843504](https://github.com/Born2BeGreeN/r_d_course_DM_Assistant/actions/runs/46467843504), commit `fda382382a89500b62d72a6064caef00e3979abd`: failure до inference через перевірку local Ollama wrapper manifest; виправлення описане в [HW2_CI.md](docs/HW2_CI.md).
- [46469141829](https://github.com/Born2BeGreeN/r_d_course_DM_Assistant/actions/runs/46469141829), commit `8d80deb4bd3276e902bd93efa78693ee30d3246f`: **failure / incomplete / exit 2**. [Оригінальний E2E report](results/hw2/e2e_v2/20261130T170739Z_4e37eef2/report.json), [GitHub provenance і checksums](results/hw2/remote/46469141829/provenance.json). Artifact `15402434092`, 479 903 bytes; JSON traces збережені в репозиторії, тому доступні після expiry GitHub artifact.

Попередній remote run мав 20/20 generation records, **16/20 scored**, **5 answer errors**, **4 judge errors**. Binary quality 9/20; exact facts 6/19; expected citation coverage 8/19; answerable coverage 5/15; wrong abstentions 5/15; correct abstentions 5/5; supported/assessed claims 2/6; structural citations 5/5. Retrieval required-unit recall на held-out — 18/19. Ці denominator-и збережені; incomplete cases не вилучені для покращення загальної якості.

У старому run було також шість grade failures. Його calibration agreement — 12/14 для binary_v2; поточний binary_v3 має окрему історичну calibration 11/14. Зміни judge/answer prompts означають, що порівняння різних runs не є ізольованим експериментом лише одного packing-параметра.

Старий E2E wall time — 630,81 с, 27 answer-path calls + 30 judge calls; зовнішня API-плата $0, compute monetary cost не виміряна. [Справжній remote retrieval report](results/hw2/remote/46469141829/retrieval.json): усі три режими мали macro Recall@5 = 1,0 на 12 development questions; MRR@5 dense_only = 0,8125, hybrid = 0,7667, hybrid_rerank = 0,8472.

Gold labels, human verdicts, thresholds і frozen corpus не змінюються для проходження CI. GitHub failure через низьку якість має лишатися failure. Локальні результати та обмеження: [execution repair](docs/HW2_EXECUTION_REPAIR.md), [packing/completeness](docs/HW2_PACKING_COMPLETENESS.md).

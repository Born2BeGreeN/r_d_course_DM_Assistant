# Homework 2 · RAG та оцінювання

## Актуальний результат · 30.11.2026

Власник схвалив остаточний ans16; усі 20 approvals перевірені, створено reviewed freeze/runtime. Dataset SHA-256: `40dbe4136938bd8656341aed9d1055ae9846256117bc17333420f28d3ae4e497`. Еталони, prompts і thresholds_v1 незмінні.

Виконано справжній local-only E2E: 20 generation records, 19/20 завершених оцінок, **incomplete, exit code 2**. Retrieval 18/19 required facts (94,7%); binary quality 7/20 (35%); essential fact matches 2/19; coverage 3/15 (20%); правильні відмови 5/5, неправильні 9/15. Faithfulness 1/6 assessed claims; структурна валідність цитат 100% не доводить semantic support.

Три answer execution errors і одна judge error блокують completeness gate; окремо не досягнуті шість quality thresholds. 33 офлайн-тести пройшли; aggregate metrics, hashes і належність citations до packed context перевірено повторно. Локальний час 317,39 с, зовнішня API-плата $0; compute не безкоштовний.

[Повний звіт, помилки, команди та наступний крок](HW2_FINAL_RUN_20261130.md). Схвалювати ans16 повторно не потрібно. Наступний крок — діагностика на development/calibration даних; не підганяти held-out еталони або пороги. Нижче збережено історію: старі pending-статуси більше не описують поточний стан.


## Чотири етапи HW2

1. **Корпус і поділ на чанки.** Щонайменше 30 документів, два формати, маніфест і метадані джерел. Порівняти поділ за структурою з фіксованими вікнами.
2. **Індекс і пошук.** Векторний пошук, BM25, повторне ранжування та фільтри. Порівняти щонайменше дві конфігурації за recall@k або MRR на 10–15 розмічених запитаннях.
3. **RAG-відповіді.** Документ і розділ для кожного твердження, контроль бюджету токенів, відмова за браку доказів і версіоновані промпти.
4. **Оцінювання та CI.** Щонайменше 20 запитань, зокрема пастки та запитання без відповіді. Детерміновані метрики, перевірка тверджень за контекстом, калібрування LLM-судді на щонайменше 10 ручних оцінках, поріг у CI та звіт із 3–5 фактичними помилками.

## Чекліст

- [ ] Зафіксувати корпус і порівняти стратегії поділу.
- [x] Розмітити пошукові запитання й виміряти пошук.
- [ ] Реалізувати відповіді з цитатами та заморозити еталонний набір.
- [ ] Калібрувати суддю, запустити оцінювання в CI й оформити звіт.

## Локальні індекси та пошук

Побудовано Qdrant embedded local і BM25 для 943 схвалених чанків. Реальні вектори розмірності 384 обчислено на CPU через офіційний int8 ONNX-варіант multilingual-e5-small, ревізія 614241f622f53c4eeff9890bdc4f31cfecc418b3. SHA-256 ваг, корпусу, tokenizer lock, коду та залежностей записано у [звіті індексації](../results/hw2/index_build.json). Модельні файли й індекси зберігаються в ігнорованих Git каталогах.

Реалізовано dense і hybrid BM25 + dense із RRF, точні AND-фільтри document_id, adventure_group, source_type та version. Обидві гілки фільтруються до top-k. Конфлікт редакцій одного document_id вимагає явного version. Докладні правила, префікси E5, ліміти, відтворення та параметри наведено в [HW2_RETRIEVAL.md](HW2_RETRIEVAL.md).

На реальному індексі пройшли сім перевірок scopes, зокрема порожні збіги та поєднання фільтрів. Повторний запит дав ідентичний журнал. Окремі синтетичні перевірки підтвердили порядок ties, обробку конфлікту версій та Unicode-токенізацію. Перевірено відхилення запиту понад 512 токенів. [Результати перевірок](../results/hw2/retrieval_checks.json).

Ілюстративний запит Nell Vey поставив відповідну HTML-нотат­ку на перше місце в dense і hybrid. Український запит «Як Орріс може почути сміх дружини так, щоб інші відвідувачі його не чули?» знайшов Orris and the crooked cake на першому місці, Playback for one listener — на другому. Для цього українського запиту BM25 не мав лексичних збігів, результати забезпечила dense-гілка. [Name hybrid](../results/hw2/retrieval_name.json), [name dense](../results/hw2/retrieval_name_dense.json), [український запит](../results/hw2/retrieval_ukrainian.json).

## CrossEncoder та запропоновані еталони · 25.11.2026

Оновлення після ручного перегляду — Roman схвалив усі 12 еталонів 25.11.2026. Checkpoint виконано, поточний результат наведено нижче. Опис pending далі фіксує стан підготовки набору.

Додано режими dense_only, hybrid і hybrid_rerank. CrossEncoder cross-encoder/mmarco-mMiniLMv2-L12-H384-v1 має зафіксовану ревізію 1427fd652930e4ba29e8149678df786c240d8825. Використовується офіційний int8 ONNX-варіант на CPU. Він оцінює ті самі перші 20 кандидатів hybrid, повертає top 5 і зберігає ranks до та після reranking разом зі сталими chunk ID.

Підготовлено [12 development-питань і таблицю перегляду](../evals/hw2/retrieval/WORKSHEET.md). Вісім питань мають точний document_id/version, чотири шукають по каталогу. Дев’ятнадцять груп доказів прив’язано до реальних фрагментів джерел, фізичних сторінок/HTML anchors, offsets і заморожених chunk ID. Сім питань потребують кількох фактів. Відволікальні фрагменти й альтернативні чанки описано окремо.

Усі еталони мають статус pending. Перегляньте WORKSHEET.md і заповніть status, reviewer, reviewed_on у [reviews.json](../evals/hw2/retrieval/reviews.json). Для підтвердженого питання status має бути approved, для помилкового — rejected із поясненням у notes. Потім виконайте `uv run --project hw2 --locked python -m hw2.retrieval_review validate --require-approved`. Структурна перевірка проходить, перевірка схвалень наразі очікувано завершується помилкою.

Питання й параметри порівняння заморожено у protocol.json. Цей development-набір зберігається окремо від майбутнього held-out answer test set. Вимірювання recall@k/MRR на підтверджених еталонах залишається наступним етапом.

Реальний CPU smoke від 25.11.2026 пройшов на dev09 і dev11. Для кожного запиту всі три режими використали той самий відфільтрований пул із 20 кандидатів, повернули top 5. CrossEncoder оцінив 40 унікальних пар, разом із повторною перевіркою — 80. Підтверджено сталі ID та порядок, порожній scope, відхилення надмірної довжини пари. Ізоляцію sibling-документів окремо перевірено синтетичними метаданими. У dev09 hybrid-кандидат із рангу 7 перейшов на ранг 2, у dev11 кандидат із рангу 10 — на ранг 2. [Повний журнал](../results/hw2/reranker_smoke_20261125.json).

Повторні cosine scores Qdrant можуть відрізнятися на рівні 1e-16. Порівняння використовує зафіксоване округлення до 10 знаків і chunk_id для ties. Повторні logits перевірено з допуском 1e-6, порядок кандидатів збігся. Валідатор додатково відхилив синтетичне схвалення без reviewer і зміну набору режимів. Генерація відповідей на цьому кроці не запускалася.

## Checkpoint на схвалених питаннях · 25.11.2026

Перевірено корпус, 12 схвалень Roman та всі question-to-evidence mappings. Виконано 36 реальних локальних запусків на одному frozen index з k=5 та однаковими фільтрами. Macro Recall@5 — 1,0000 для всіх трьох режимів, по 19/19 знайдених окремих фактів. MRR@5 — 0,7986 для dense_only, 0,7250 для hybrid та 0,8472 для hybrid_rerank. Hybrid погіршив MRR проти dense. Reranking покращив середній MRR, зберігши окремі регресії, зокрема dev06 із рангу 1 до 2.

Для наступних кроків обрано hybrid_rerank, top 5 із hybrid pool 20. Стратегія, індекс і фільтри зафіксовані в [selected_strategy.json](../results/hw2/checkpoint_20261125/selected_strategy.json). Пороги relevance/abstention залишено null зі статусом not_calibrated, оскільки цей набір містить лише answerable-питання. Середня warmed latency — 283,6 / 275,2 / 591,7 мс відповідно.

Offline checker повторно підтвердив метрики, scope, locators та відбитки всіх 36 записів. [Checkpoint із реальними відмінностями, обмеженнями й командами публікації](HW2_CHECKPOINT.md). [Покрокові результати](../results/hw2/checkpoint_20261125/per_question.csv).

## Локальний запуск

З кореня репозиторію, з Python 3.12 і uv:

```powershell
uv sync --project hw2 --locked
uv run --project hw2 --locked python -m hw2 --help
uv run --project hw2 --locked python -m hw2 demo --help
uv run --project hw2 --locked python -m hw2 demo
```

`demo` зараз виводить повідомлення про незавершену реалізацію в stderr і завершується з кодом 1. CLI використовує стандартну бібліотеку. Підключення адаптерів HW1 потребуватиме окремих залежностей HW2: `openai`, `python-dotenv` і `httpx`.

Корпус зберігатиметься в `data/hw2/`, промпти — у `prompts/hw2/`, матеріали оцінювання — в `evals/hw2/`, виміряні результати — у `results/hw2/`.

Активний дескриптор HW1 посилається на `data/ocr_revisions/windows-v1/manifest.jsonl`. Хеш збігається з дескриптором. Маніфест містить 30 входів у 27 групах пригод і може бути джерелом метаданих для майбутнього відбору корпусу HW2.

## Інвентар джерел · 24.11.2026

**Вимогу до корпусу виконано.** Після схвалення HTML і перевірки контрольних сум доступні 34 незалежні документи у трьох форматах. Дублікатів за ідентифікатором або байтами — 0. [Звіт про покриття після схвалення](../results/hw2/source_coverage_html_approved_20261124.json).

Для відтворення публічного корпусу з кореня репозиторію потрібні Python 3.12, uv та доступ до сайту видавця під час першого завантаження.

```powershell
uv run --project hw2 --locked python -m hw2.sources --fetch --require-gate
```

Команда бере з [інвентарю](../data/hw2/sources.jsonl) рядки зі статусом `approved`, завантажує відсутні PDF у `data/hw2/downloads/` і звіряє SHA-256 кожного PDF та обох включених у проєкт Markdown-файлів. Повторна перевірка без `--fetch` працює офлайн. Якщо байти видавця зміняться, команда повідомить про помилку. Для нової редакції слід окремо перевірити джерело, версію та хеш.

| Джерела | Документів | Використання |
|---|---:|---|
| Окремі пригоди Trilemma Adventures, PDF | 30 | Публічний некомерційний навчальний корпус. У кожному PDF є авторські кредити та CC BY-NC 3.0 або 4.0. Інвентар містить пряме посилання, сторінку публікації й ліцензію конкретного файла. |
| Old Mott і Fallen Star Alchemy, Markdown | 2 | Окремі авторські нотатки PhD20 про NPC і локацію. Оригінальні байти зафіксовано разом із посиланням на ревізію та ліцензією CC BY 4.0 з метаданих кожної нотатки. Ілюстрація, на яку посилається Fallen Star Alchemy, поза текстовим корпусом. |
| Оригінали HW1, PDF | 30 | Локальні кандидати. Видання та умови публічного повторного використання перевіряються окремо. Старі записи Git дозволяють звірити байти. |
| Власні нотатки про Nell Vey та Borrowed Echo Booth, HTML | 2 | Самостійні сцени версії 1.0. Власник репозиторію переглянув і схвалив обидва тексти для публічного HW2 24.11.2026. |

Поле `document_id` позначає конкретний твір. Використовуйте його для відповідей про окремий епізод або домашнє доповнення. Для точної редакції додатково звіряйте `version` і `raw_sha256`. Спільний `adventure_group` дозволяє розширити пошук на пов’язані твори. Заміни між епізодами чи редакціями потребують окремого підтвердження.

У локальному робочому дереві додайте прапорець `--audit-hw1`, щоб перевірити інвентар підготовки, активний маніфест, оригінали та тексти. Індекс Git містить 51 шлях PDF. У `data/raw/` перевірено 40 оригіналів за SHA-256, з них 30 вибрано активним маніфестом. Кожен із цих 30 має побайтовий відповідник в індексі за іншим шляхом. Поле `hw1_input` прив’язує текст, фізичні сторінки та хеш до оригіналу. У підрахунок документів ці похідні тексти не входять.

Обидва HTML версії 1.0 схвалено власником репозиторію для публічного HW2 24 листопада 2026 року. Запис human_review у sources.jsonl прив’язує підтвердження до версії та перевіреного SHA-256. Статус джерел — approved, їхні 13 чанків мають public_index_eligible=true. Локальне додавання HTML завершено. Публікація файлів у ревізії Git для CI залишається наступним окремим кроком. Після зміни тексту потрібна перевірка нової версії.


## RAG-відповідь · 26.11.2026

Актуальний стан: demo реалізовано; попередні записи про pending описують початковий етап.

- [x] Окрема схема та версіоновані промпти, local qwen2.5:3b через HW1 OllamaProvider.
- [x] Точний packed context, budgets/telemetry, scope/citation/span checks та семантичний суддя.
- [x] CLI demo/question, офлайн-захисти та реальні локальні smoke-журнали.
- [ ] Held-out answer-набір, ручна калібровка судді та фінальна оцінка RAG/CI.

Поточний режим — витягові атомарні твердження мовою джерела з українським оформленням. Довільний український переказ вимкнено через реальну помилку v2. [Історія ревізій](../prompts/hw2/RAG_CHANGELOG.md), [результати та команди](HW2_ANSWER.md). Старий checkpoint і його lock збережено; новий runtime-index відрізняється лише залежностями адаптера, що перевіряється кодом. Чужі зміни, labels, HW1 та історичні результати збережено. Push не виконано.

## Held-out answer candidates · 26.11.2026

- [x] Підготовлено 20 кандидатів: 12 ordinary, 4 trap, 4 no_answer; незалежна answerability — 15/5.
- [x] Source/chunk round-trip, provenance, duplicate/balance validator, worksheet та strict runtime boundary без gold/manual labels.
- [ ] Людський перегляд **ans01–ans20**; жодного approval не додано автоматично.
- [ ] **ans16**: перегляд двох нових DM-редакцій Lantern Quay, дозвіл публічного corpus, ingestion та новий index/strategy. Staged IDs не є runtime chunks.
- [ ] Після справжнього перегляду та source promotion — freeze dataset/model/retrieval/prompts. Held-out генерацію ще не запускали.

[Аркуш перегляду](../evals/hw2/answers/WORKSHEET.md), [точні дії та команди](../evals/hw2/answers/README.md), [звіт валідатора](../evals/hw2/answers/validation.json). Calibration inputs ще не створено; для них є окремий registry. Попередній corpus, індекси, prompts і ручні retrieval labels збережено.

## Людський перегляд · 28.11.2026

Власник репозиторію явно схвалив ans01–ans15 та ans17–ans20 (19 записів), а також Lantern Quay 1.0 і 2.0 для публічного HW2. Рішення датоване 2026-11-28, зафіксоване з поточними record/source SHA-256 у evals/hw2/answers/human_review_20261128.json. Еталонні поля та байти HTML не змінено; повторного дозволу на ці джерела не потрібно.

Pending лише ans16. Залишається включення обох редакцій до corpus, новий індекс/strategy, прив’язка до runtime chunk IDs і фінальний перегляд цього питання. Dataset freeze та held-out модельний прогін ще не виконані.

## Детерміновані scorers і сліпе калібрування судді · 28.11.2026

- [x] Детерміновані fact/alias та document/section citation scorers; exact supplied-context IDs, scope, metadata, span checks; coverage й abstentions окремо від semantic faithfulness.
- [x] Окремий versioned judge v1: atomic segmentation, supported/contradicted/not_established і correctness за evaluator-only references. Timeout/schema/missing judge — eval_error; порожня відповідь не отримує perfect faithfulness.
- [x] Зібрано 14 реальних локальних calibration-відповідей (12 reviewed retrieval development + 2 попередні негативні smoke). Held-out питання не використано.
- [ ] Людські **pass/fail** для cal_dev01–cal_dev12, cal_missing, cal_wrong_scope. Усі labels порожні; машинні verdicts не обчислено й не показано.
- [ ] Після ручних оцінок — live local evaluator run і порівняння judge з людиною. Це ще не завершена калібровка.

[Що перевірити і де вводити оцінки](../evals/hw2/judge_calibration/README.md), [сліпий аркуш](../evals/hw2/judge_calibration/WORKSHEET.md), [поля оцінок](../evals/hw2/judge_calibration/human_reviews.json). Answerer prompts, held-out labels, HW1 та старі журнали збережено. Нових платних викликів немає.

## Перший запуск judge після людського перегляду · 28.11.2026

Roman заповнив усі 14 calibration labels (6 pass, 8 fail); SHA-256 відповідей і людського файлу перевірено. Виконано три команди README через локальний uv: тести (13/13 після виправлення тесту, залежного від pending-стану), --check-ready, score_calibration. Машинні оцінки та порівняння записано в results/hw2/calibration/20261128T124748Z_de9dd445/.

Judge v1: завершені оцінки 4/14; збіг із людиною 2/4. Десять eval_error: 6 через upstream answer execution errors, 4 через суперечливі abstention verdicts. Не зараховувати їх як pass чи успішний збіг. Faithfulness 0/6 стосується лише оцінених тверджень і не є загальною точністю RAG. Answerable coverage 4/12, правильні відмови 2, неправильні відмови 2; ще 6 помилок виконання answerer обліковано окремо.

Людський етап завершено; надійність судді ще не підтверджена. Наступний крок — діагностика judge/answerer і окрема ревізія оцінювання без перезапису v1. Held-out/ans16 не запускалися. Платних викликів немає. Ваші ручні оцінки збережено без змін.

## E2E gate та повторна calibration-перевірка · 28.11.2026

Перевірено 14 справжніх human verdicts і незмінність відповідей. Незалежний від human labels prompt binary_v2 дав agreement **12/14**, confusion (human rows / judge columns pass,fail): pass=(4,2), fail=(0,8), eval_error=0. Помилково відхилено cal_missing і cal_wrong_scope. Це tuning на тому самому наборі після v1, не independent validation; обидві моделі — qwen2.5:3b. Старий v1 з 2/14 agreement і 10 errors збережено.

До held-out outcomes зафіксовано thresholds_v1 та protocol binding. Єдина команда: `uv run --project hw2 --locked python -m evals.hw2.e2e`. Повертає nonzero при grade failure або неповній оцінці; always-abstain не може пройти.

Фактичний E2E запуск **blocked**: pending лише ans16, потрібні corpus/index promotion і reviewed freeze. 0 held-out generations; фінальні метрики не обчислено. Наявні 19 approvals не змінено. Calibration коштувала 55,54 с локального часу, 17 286/452 tokens, зовнішня API-плата $0; вартість compute не вимірювали. [Повний звіт, таблиця та команди](HW2_E2E.md).


## Lantern Quay corpus/index promotion · 29.11.2026

**Оновлення 29.11.2026:** технічне включення Lantern Quay 1.0/2.0 завершено. Новий корпус PDF/HTML: **34 редакції, 33 логічні документи, 949 чанків**. Старі 943 чанки незмінні. ans16 тепер має справжній chunk ID; залишилися тільки його остаточний human review і наступний freeze. Ваші 19 інших approvals і 14 calibration verdicts збережені. Фінальну якість ще не виміряно.

- [x] Збережено попередні корпус, код і labels у `data/hw2/corpus_snapshots/pre_lantern_20261129/`; історичні результати не перезаписано.
- [x] Обидві approved редакції ingested, перевірені повторна збірка та citation round-trip; CPU Qdrant/BM25 індекс перебудовано.
- [x] Явна version scope має пріоритет; без version обирається лише current за взаємними supersedes/superseded_by. Неоднозначність відхиляється.
- [x] 13 реальних retrieval scopes у dense/hybrid/hybrid_rerank плюс стабільний повтор. Новий index `9bc57fcd186681ed38f61639c66d63e7a501c67451606c77860560c8ac000ff4`.
- [x] ans16 прив’язано до `chunk_a370505aa2bc3935cdcf0dee`, version 2.0, Night signal, anchor night-signal.
- [ ] [Ваш остаточний перегляд ans16](HW2_ANS16_REVIEW.md).
- [ ] Reviewed dataset freeze та held-out E2E. Поточний preflight блокується лише на review/freeze; фінальних метрик немає.

Новий protocol v2 зберігає thresholds_v1. Зовнішніх платних викликів і push немає. Деталі: `results/hw2/corpus_v2_20261129/`.


## CI quality gate · 30.11.2026

- [x] Workflow push/pull_request з contents:read, SHA-pinned actions, Python 3.12.12/uv 0.13.5 та locked dependencies.
- [x] Approved corpus/hash provision, CPU model/index setup, loopback Ollama immutable image й calibrated profile verification.
- [x] Current retrieval + full held-out generation/scoring/judge/threshold command, bounded timeouts, failure artifacts; cache тільки weights.
- [x] Локально: 36 real retrieval queries, 24 unit tests, YAML/bash checks; disposable bad-score exit=1, incomplete gate exit=2.
- [ ] Чистий Linux/Docker runner і справжній GitHub Actions run: ще не виконані; remote URL відсутній. Основні HW2 prerequisites потребують вибіркового додавання до Git.
- [ ] Відомі held-out quality/execution failures залишають gate червоним; пороги не змінено.

[Workflow, точна clean-run команда, передумови й file list](HW2_CI.md). Push/commit не виконано; unrelated HW1/PDF зміни збережені.


## Підсумкові deliverables · 30.11.2026

- [x] Root REPORT доповнено окремою HW2 секцією: retrieval comparison, фінальні чисельники/знаменники, calibration 12/14, п’ять реальних помилок, витрати та обмеження. HW1 prefix збережено побайтово.
- [x] Root README: чинний quickstart, verified demo, provenance/acquisition, chunking comparison/rationale, setup/scope/evals і посилання на HW1 launcher.
- [x] 45 HW2 offline tests; реальне post-setup demo; ізольована збірка без індексу та .env з reused verified inputs/weights/environment, demo exit 0.
- [x] Offline HW1 archived review: 240/240 result hashes, 229 succeeded / 11 failed, нових HW1 model calls немає.
- [x] Link/artifact/frozen-hash перевірки, checklist 10+10+8+10+2, точний submission allowlist і вибіркові git-команди.
- [ ] Quality gate залишається incomplete/2, нижче шести порогів; remote GitHub Actions і чистий Linux/network download run pending.
- [ ] Ваш review, commit/push і повідомлення курсу; visibility не змінено.

[Здача та фактично виконані перевірки](HW2_SUBMISSION.md), [звіт](../REPORT.md#hw2-report), [quickstart](../README.md#hw2-quickstart). Жодного самоприсвоєння балів або приховування failures.

## Публікація та remote CI · 30.11.2026

- [x] Звичайний commit/push `fda382382a89500b62d72a6064caef00e3979abd` у `origin/hw2-rag-evals`, лише 234 reviewed files. Unrelated зміни, visibility та історія не змінені.
- [x] Спостережено [run 46467843504](https://github.com/Born2BeGreeN/r_d_course_DM_Assistant/actions/runs/46467843504): failure на перевірці local Ollama wrapper hash, до answer eval. Clean provision, Docker/model pull успішні, artifacts збережено.
- [x] Реальний дефект виправлено без зміни expected model/gold/thresholds: canonical manifest і всі blob hashes/sizes перевіряються окремо від wrapper. 6 targeted tests і справжній локальний cache PASS.
- [ ] Повторний remote quality gate ще потребує спостереження; історичний held-out fail залишається чинним. [Діагностика](HW2_CI.md).

## Усунення answerer/judge execution errors · 30.11.2026

- [x] answer_v5 вибирає immutable span IDs; verify_v4 перевіряє один claim за виклик. boundaries_v2 розбиває точний текст за межами, binary_v3 прибирає дублювання контексту. Невідомі citations, scope violations, непідтримані claims та збої моделі не перетворюються на успіх.
- [x] Нові `freeze_v3.json` / `run_protocol_v3.json`; gold, 20 human approvals, calibration reviews, corpus, retrieval strategy і thresholds побайтово незмінні. Історичні результати збережені.
- [x] 61 offline test, 4 реальні development smoke runs, локальний CI profile та підсумкові hash/score/budget consistency checks пройшли.
- [x] [E2E 20261130T191515Z_526ce0fc](../results/hw2/e2e_v3/20261130T191515Z_526ce0fc/report.json): **20/20 generated, 20/20 scored, 0 answer errors, 0 judge errors, 0 infrastructure failures**. Ціль усунення execution errors виконана.
- [ ] Quality gate: **exit 1 / grade_failed**, сім порогів не пройдено. Binary quality 7/20, facts 3/19, coverage 4/15, faithfulness 2/8; покращення execution не означає достатньої якості.
- [ ] Нова [калібровка](../results/hw2/calibration_v3/20261130T191233Z_6a870920/report.json): 14/14 оцінено без errors, agreement **11/14**, нижче 80%; три false passes. Same-model bias і повторне використання calibration set явно збережені як обмеження.
- [ ] Зміни ще локальні; нового commit/push або підтвердженого GitHub Actions run цього кроку немає. Повторний manual review gold не потрібний.

Причини, команди, метрики з denominators, витрати та наступні дії: [HW2_EXECUTION_REPAIR.md](HW2_EXECUTION_REPAIR.md).

## Packing і повнота на development · 01.12.2026

- [x] Незмінні 14 development/calibration питань, 19 required facts, scopes і retrieved IDs. Gold, human verdicts, corpus, retrieval/model fingerprints та thresholds не змінено; held-out inference не виконувався.
- [x] Реальний baseline v5, відхилений v6 planner pilot, два повні v7 packing-прогони 2000/4000 байт і свіжий фінальний v8 run. Збережено всі спроби й регресії.
- [x] Поточний v8: **7/19 facts проти 2/19**, **8/12 answerable coverage проти 5/12**, 2/2 правильні негативні відмови, 0 execution/structural errors. Packing зберігає 19/19 facts в обох варіантах; головне покращення — selection/verifier і підтримка source lists/rows.
- [x] 4000-byte evidence cap обрано за виміряним fact-completeness пріоритетом, повні stage budgets перевіряються у вікні 8192. Assertion-shape guard відкидає headers/обірвану прозу без додавання фактів.
- [x] Нові freeze/protocol v4, 74 offline tests, preflight та справжнє demo exit 0. [Підсумок, порівняння, команди й artifacts](HW2_PACKING_COMPLETENESS.md).
- [ ] Judge ненадійний: на нових development answers binary 12/14 pass суперечить faithfulness 2/30; є очевидні false passes для відмов. Human labels не перенесені на нові answers; старе calibration agreement 11/14 не змінювалося.
- [ ] Поточний v4 held-out/CI quality ще не виміряний. Попередній v3 20/20 execution — історичний результат іншого runtime. Thresholds не знижені; commit/push і remote run цього кроку не виконувалися.


## HW2: актуальний remote run · 01.12.2026

[GitHub Actions 46543571118](https://github.com/Born2BeGreeN/r_d_course_DM_Assistant/actions/runs/46543571118) для commit `78362c2dc909eda457cf2fed0343c60bf2c46865` завершився **failure / grade_failed / exit 1**. Реальне виконання поточного answer_v8 / protocol v4: **generated 20/20, scored 20/20, answer errors 0, judge errors 0, infrastructure failures 0**. Це новий clean-run результат; попередні локальні й remote вимірювання збережено.

Факти **7/19**, expected citation coverage **11/19**, answerable coverage **11/15**, wrong abstentions **4/15**, correct abstentions **5/5**, held-out retrieval **18/19**, structural citations **14/14**, judge faithfulness **2/32**. Binary judge дав 17/20 pass, але його calibration agreement **11/14** нижче порога; це не 85% людськи підтвердженої правильності. Не пройдено **шість quality thresholds**, gold і пороги незмінні. API charge $0; compute monetary cost не виміряна.

[Повні метрики, retrieval comparison, три фактичні помилки, provenance та висновки](HW2_REMOTE_RUNS.md). Технічне execution виправлено; повнота відповідей і надійність judge потребують подальшої роботи на development/calibration. Повторно схвалювати наявні gold labels не потрібно. Історичні pending-нотатки вище описують стан на момент відповідних етапів.

# Adventure Assistant — Homework 1

Помічник Dungeon Master для вилучення фактів із RPG-пригод у JSON-картки. Реалізовано тільки **Structured Extraction Service**: спільна Pydantic schema, OpenAI/Ollama adapters, bounded retry/repair pipeline та offline evaluation. RAG, UI, deployment, агенти й fine-tuning — наступні milestones.

Збережений експеримент від 01.11.2026: **240 records, 229 schema-valid, 11 failed**, усі вісім combinations мають 30 attempted, missing/skipped=0. V1 120 records використано повторно, виконано 120 v2; failures збережено. [REPORT.md](REPORT.md) містить eight-row і per-field таблиці, source-backed помилки та обґрунтований експериментальний вибір. [Mentor audit](docs/HW1_AUDIT.md) і [submission checklist](docs/SUBMISSION_CHECKLIST.md) відокремлюють завершене evidence від відкритих питань.

## Передумови

- **Python 3.12**: саме `>=3.12,<3.13` за [pyproject.toml](pyproject.toml), `.python-version` = 3.12. Курс допускає 3.11+, цей проєкт свідомо pin-ить 3.12.
- `uv`; інтернет потрібен для першого встановлення Python/packages. [Офіційні способи встановлення uv](https://docs.astral.sh/uv/getting-started/installation/).
- Для **offline review** достатньо saved texts, labels, manifests, snapshot, schema/prompts і двох saved run directories. API key, Ollama, PDF та extraction cache не потрібні.
- Для **online run** потрібні OpenAI API credentials, доступ саме до configured model, локальний Ollama із configured model та бюджет. Збережені успішні live calls підтверджують стан на 01.11.2026; сьогоднішню доступність provider/service audit не перевіряє live-запитом.
- Оригінальні 40 PDF у `data/raw/` потрібні для повторного pypdf extraction і повної перевірки source provenance. Вони ігноруються Git; права на передачу матеріалів перевіряє власник корпусу.

## Setup: Windows PowerShell

Виконуйте команди з кореня репозиторію. Якщо uv ще не встановлено й Python/pip доступні:

```powershell
python -m pip install uv
```

Після встановлення uv:

```powershell
uv python install 3.12
uv sync --locked
uv run --locked python --version
```

`uv sync --locked` встановлює locked dependencies та pytest у `.venv`, без пакування проєкту (`package=false`). `uv.lock` не оновлюйте для повторного аналізу. У цьому workspace доступний локальний launcher `.\.tools\bin\uv.exe`; його можна підставити замість `uv`. Каталоги `.tools/`, `.venv/` і caches не є частиною submission. PowerShell ExecutionPolicy змінювати не потрібно.

Audit 02.11.2026 перевірив поточне середовище через `uv sync --locked --offline --dry-run`: змін не потрібно. Це не заявляє про перевірене встановлення на чистій ОС.

### Локальні credentials

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Відредагуйте `.env` локально; ключі не додавайте в Git, чат або logs. [`.env.example`](.env.example) містить порожній `OPENAI_API_KEY` та несекретні defaults.

| Змінна | Призначення |
|---|---|
| `OPENAI_API_KEY` | Тільки ваш provider key, потрібний для OpenAI online calls |
| `PROVIDER_MODEL` | `gpt-4o-mini` у saved experiment; інший model ID без reviewed pricing profile відхиляється |
| `LOCAL_MODEL` | `qwen2.5:3b` |
| `OLLAMA_BASE_URL` | `http://localhost:11434`; adapter допускає лише loopback service |

Environment values мають пріоритет над `.env`. **Sampling A/B, context size, timeouts, retry/repair limits та output cap основного CLI беруться з [config.json](config.json)**. `LOCAL_TIMEOUT_S`, `LOCAL_TEMPERATURE`, `LOCAL_TOP_P`, `OLLAMA_CONTEXT_SIZE` та `LOCAL_MAX_OUTPUT_TOKENS` у `.env.example` налаштовують standalone local smoke; вони не перевизначають основну A/B матрицю.

### Ollama / model setup — тільки для online роботи

Встановіть [Ollama для Windows](https://ollama.com/download/windows); після цього відкрийте новий PowerShell. [Офіційний CLI reference](https://docs.ollama.com/cli).

```powershell
ollama --version
ollama list
ollama pull qwen2.5:3b
ollama show qwen2.5:3b
```

Якщо фоновий застосунок не запустив service, в окремому терміналі:

```powershell
ollama serve
```

Не запускайте другий server на зайнятому port. `pull/show` не є extraction benchmark. Digest/version/context нового service можуть відрізнятися від saved experiment; такі measurements не можна автоматично змішувати. Cloud model або інша більша модель не підставляється. [OLLAMA_ADAPTER.md](docs/OLLAMA_ADAPTER.md) містить API contract і історичні smoke reports.

## Перевірки без model calls

```powershell
uv run --locked python -m pytest -q
uv run --locked python scripts/validate_golden.py validate
uv run --locked python main.py --dry-run
```

Dry-run перевіряє frozen artifacts, review gate, settings/prompts/pricing і recorded budget; показує **240 planned initial executions**, не створює generation results і не перевіряє network readiness. Model generation calls=0. За відсутньої передумови матриця не зменшується автоматично.

Для повного source audit, якщо локально є PDF:

```powershell
uv run --locked python scripts/prepare_data.py validate --manifest data/ocr_revisions/windows-v1/manifest.jsonl
```

Цей validator перевіряє оригінальні PDF hashes, а за доступного extraction cache — відповідність source pages/slices. Відсутній PDF тут є помилкою provenance validation; він не потрібен offline evaluator-у для вже frozen inputs.

## Дійсний однокомандний online run після setup

```powershell
uv run python main.py
```

**Це реальні generation calls**, включно з платним OpenAI API. Команда створює новий unique run ID і запускає послідовно всі **30 × OpenAI/Ollama × v1/v2 × A/B = 240 initial executions**, із максимум чотирма attempts на text/configuration. На audit-кроці цю команду не запускали; збережена complete matrix реально виконана двома run selectors із reuse v1, а не новим повним bare-command benchmark.

Для вже збережених результатів використовуйте offline analysis нижче: повторні model calls заради нових timestamps не потрібні. Selectors: `--provider openai|ollama|all`, `--prompt v1|v2|all`, `--sampling A|B|all`, повторюваний `--text EXACT_TEXT_ID`, `--config`, `--run-id`. Без selectors — вся матриця.

`--resume RUN_ID` вимагає тієї самої повної identity та **тих самих selectors**. Наприклад, saved v2 run має selector `--prompt v2`. Зміна source/schema/prompt/settings/runtime/dependencies блокує reuse; terminal failed records теж зберігаються. Partial/in-flight attempts і stale lock потребують reconciliation, а не автоматичного повтору. За неверифікованих credentials/global config/quota/budget batch зупиняється.

### Очікувані outputs

| Шлях | Зміст |
|---|---|
| `results/runs/<run_id>/run.json` | Повний protocol, planned jobs, model/runtime/code/config/snapshot hashes |
| `jobs/<job_id>/attempt_*.intent.json` | Durable intent/reservation, stage, request hashes, timeout |
| `attempt_*.response.json` | Raw response/usage/error **до** validation |
| `attempt_*.validation.json` | Schema result і errors, якщо відповідь дійшла до validation |
| `result.json` + `result.sha256` | Final card/null, attempts, first/final validity, retries/repair counts, latency, usage/cost |
| `summary_*.json` | Batch outcomes, stopped flag, cumulative accounted cost |
| `results/budget.sqlite3` | Спільний cumulative homework ledger; не видаляти для «нового» ліміту |
| `results/evaluations/<unique_id>/` | Offline summary JSON/Markdown, `field_metrics.csv`, `disagreements.jsonl` |

Exit 0 означає успішні selected executions. Nonzero може означати preflight/budget blocker **або** terminal extraction failures після проходження всіх jobs: перевіряйте `record_count`, `stopped`, missing/skipped. Історичні результати не перезаписуються. Докладний [pipeline contract](docs/PIPELINE.md).

## Offline evaluation для ментора

```powershell
uv run --locked python -m src.evaluate --run results/runs/hw1_baseline_20261101_v1_ab --run results/runs/hw1_final_20261101_v2_ab
```

Команда читає 120 v1 + 120 v2 records, нічого не генерує й створює новий evaluation directory. Можна додати `--output results/evaluations/NEW_UNIQUE_NAME`; наявний output не перезаписується. `--run` потрібно повторити для кожного disjoint compatible run. Змішування несумісних protocols або overlapping repeated executions відхиляється, а не вибирається найкраща відповідь.

[Saved final evaluation](results/evaluations/hw1_final_20261101/summary.json) і [audit re-evaluation](results/evaluations/mentor_audit_20261102/summary.json) дають ті самі вісім metric rows. [64 field rows CSV](results/evaluations/hw1_final_20261101/field_metrics.csv) та [disagreements](results/evaluations/hw1_final_20261101/disagreements.jsonl) мають сталі denominators 10 golden / 30 texts, включно з failures. [Правила evaluator](docs/EVALUATION.md) описують exact matching та percentile type 7. На audit перевірено також isolated копію без `.env`, PDF, extraction cache і ledger, із заблокованими sockets; використано наявний Python environment, не чисту ОС.

## Dataset provenance і golden labels

[Inventory](data/preparation_inventory.json): 40 наданих PDF / 680 сторінок. [Active descriptor](data/active_dataset.json) указує на [manifest OCR revision](data/ocr_revisions/windows-v1/manifest.jsonl): 30 inputs, 30 document IDs, 27 adventure groups, splits **10 golden / 3 development / 17 corpus**. 12 inputs — увесь text layer PDF, 6 — завершений narrative section, 12 — інші контекстні сцени/розділи. Фрагменти не названо незалежними PDF. Pypdf читає text layer, не OCR; прийняті 20 OCR lines змінили тільки один corpus input. Повні [preparation](docs/DATA_PREPARATION.md) та [OCR reports](docs/OCR_FALLBACK.md) містять відомі дефекти й unresolved pages.

[Reviewed status](data/annotation_status.json) містить 10 labels із reviewer Roman; [frozen snapshot](data/evaluation_snapshots/hw1_2026-10-31_b69c493a71b2/snapshot.json) фіксує exact input/schema/guide/annotation hashes. `prepared_not_evaluation_frozen` у старому active pointer — історичний статус підготовки, не підстава ігнорувати наступний frozen snapshot. Source URL невідомі; author metadata/publication notices не доводять права перепоширення.

Відомий semantic review gap: п'ять golden hooks довші за guide limit 40 слів. Не змінюйте labels, guide або schema для поліпшення метрик. Після узгодженого виправлення потрібні новий snapshot і переоцінювання; за змінених input/schema/prompt/measurement policy — окремі сумісні reruns. Source facts, відсутні у finalized OCR/text, не домислюються. [Annotation guide](docs/ANNOTATION_GUIDE.md), [manual workflow](docs/MANUAL_ANNOTATION.md).

## Бюджет, secrets і точні bytes

Збережений cumulative tariff estimate на завершення експерименту **$0.1356978**, залишок homework cap **$4.8643022**. Matrix estimate **$0.1352460**; paid-provider attempts разом зі smoke — 121. Local API $0, actual provider invoice/free-quota charges і hardware/energy cost невідомі. Ціни в config — snapshot 01.11.2026, не сьогоднішня гарантія. Перед майбутніми live calls звірте доступність і тариф; automatic model substitution немає. Ledger reserves консервативну суму до виклику, unknown usage не вважає нульовою external charge; application estimates не гарантують final bill.

[`.gitignore`](.gitignore) виключає `.env`, secret-bearing environment variants, `.venv`, `.tools`, caches, `data/raw`, `data/extracted`, `data/ocr`; `.env.example`, selected texts, labels/manifests і genuine results trackable. [`.gitattributes`](.gitattributes) **вимикає line-ending conversion**, бо frozen hashes та mixed LF/CRLF мають залишатися побайтово точними. Не запускайте renormalization поверх frozen artifacts.

Пакет для публікації не включає оригінальні PDF, проміжні extraction files, справжні environment files і сторонні зміни workspace. Legacy PDF, уже наявні в Git history, залишаються без змін: ignore rules не видаляють історичні файли. Перед передачею перевірте [submission checklist](docs/SUBMISSION_CHECKLIST.md).

## Troubleshooting

| Симптом | Дія |
|---|---|
| `uv` не знайдено | Встановіть uv, відкрийте новий shell; у цьому workspace є `.\.tools\bin\uv.exe`. Не змінюйте ExecutionPolicy |
| `PermissionError` у pytest TEMP/cache | Використайте новий workspace-local basetemp за командою нижче; не змінюйте ACL/security settings |
| Missing `.env` / `OPENAI_API_KEY` | Offline evaluation ключа не потребує; для online налаштуйте локальний `.env`, не друкуйте key |
| Ollama connection refused / model missing | Запустіть service і перевірте `ollama list`, `ollama pull qwen2.5:3b`; інша модель не підставляється |
| Frozen hash / CRLF mismatch | Перевірте `.gitattributes` і точні source bytes; відновлюйте авторизовану frozen revision, не переписуйте hashes/stamps для обходу gate |
| Golden gate не проходить | Читайте конкретний path/error; current labels не auto-repair. Blank/pending templates не є golden |
| `active.lock` / partial job | Спочатку перевірте, чи процес завершився, і raw intents/ledger. Не видаляйте evidence та не повторюйте unknown paid calls автоматично |
| Context/output limit / timeout | Збережіть failure. Нові context/output/timeout settings — інший protocol; не підмішуйте його до final comparison |
| Budget exhausted / unknown history | Звірте ledger/raw attempts і external spend; не видаляйте history й не підвищуйте homework cap понад $5 |
| Re-evaluation output already exists | Задайте новий `--output` або опустіть його; історичні results лишаються незмінними |

Перевірений обхід Windows pytest TEMP/cache ACL failure:

```powershell
$mentorTestBase = Join-Path $PWD ('.tools/pytest_mentor_' + [guid]::NewGuid().ToString('N'))
uv run --locked python -m pytest -q -p no:cacheprovider --basetemp $mentorTestBase
```

Basetemp має бути новим спеціальним test directory: pytest може очищати його. Не вказуйте там project/data/results directory.

## Структура і review entry points

| Шлях | Призначення |
|---|---|
| `src/schema.py`, `src/providers.py`, `src/ollama.py` | Shared schema/contract і adapters |
| `src/pipeline.py`, `src/budget.py`, `main.py`, `config.json` | Execution, retries/repair, persistence, cumulative budget і CLI |
| `src/evaluate.py`, `tests/` | Offline scoring і synthetic/mocked regression checks |
| `prompts/v1.txt`, `prompts/v2.txt`, `prompts/repair_v1.txt` | Дві extraction versions та fixed repair; evidence у changelog |
| `data/`, `results/` | Provenance, frozen labels/inputs, historical raw measurements і derived evaluations |
| `REPORT.md`, `docs/HW1_AUDIT.md`, `docs/SUBMISSION_CHECKLIST.md` | Результати, requirement status і підготовка до передачі |

Звіти старих етапів у `docs/PROGRESS.md` зберігають історичні pending/blocked counts; для фактичного final state використовуйте REPORT, frozen snapshot, raw run headers та mentor audit.


## Homework 2 · ingestion і поділ на чанки

Відтворення з кореня репозиторію після setup

```powershell
uv sync --project hw2 --locked
uv run --project hw2 --locked python -m hw2.sources --fetch --require-gate
uv run --project hw2 --locked python -m hw2.ingest --fetch-tokenizer
uv run --project hw2 --locked python -m hw2.ingest --verify
```

Збірка обробляє 30 approved PDF і дві локальні HTML-нотатки. Власник репозиторію схвалив обидва HTML версії 1.0 для публічного HW2 24.11.2026. Підтвердження зафіксовано разом із SHA-256 у sources.jsonl, їхні чанки мають public_index_eligible=true. 30 PDF HW1 з непідтвердженими правами та два Markdown-документи виключено з цього PDF/HTML-кроку з явною причиною у звіті. Для вибраних публічних PDF відповідної перевіреної OCR-ревізії HW1 немає. Використано сумісні маркери [PDF_PAGE=N], екстракцію повних файлів, нумерацію фізичних сторінок від 1.

[manifest.jsonl](data/hw2/manifest.jsonl) містить нормалізований текст, блоки, координати PDF, вилучені повторні колонтитули, статуси та попередження. [chunks.jsonl](data/hw2/chunks.jsonl) містить 943 чанки з document_id, adventure_group, locator, title, version/date, sections/anchor, pages, raw_sha256 і normalized_sha256. start/end — індекси Unicode-символів у normalized_text, початок включено, кінець виключено. Fallback-розділи позначено fallback_section=true. Дедуплікація працює за SHA-256 нормалізованого документа, alias_of зберігає зв’язок із канонічним документом.

HTML зберігає порядок заголовків, абзаців, елементів списків і таблиць. Кожен рядок таблиці повторює відповідні заголовки колонок. Навігацію, стилі, скрипти та footer вилучено. PDF використовує текстові блоки й координати PyMuPDF у native content order. Виявлення заголовків за розміром шрифту та регістром евристичне. Порядок колонок і зв’язки PDF-таблиць потребують перегляду й мають явні flags. Розріджені сторінки та нечитабельні символи також позначаються. Карти залишаються в оригінальних PDF. Нормалізація застосовує NFC, пробіли й з’єднання розриву слова за soft hyphen. Звичайні дефіси збережено через неоднозначність.

Токенізатор intfloat/multilingual-e5-small зафіксовано ревізією 614241f622f53c4eeff9890bdc4f31cfecc418b3 та SHA-256 у data/hw2/tokenizer/lock.json. Файли токенізатора завантажуються окремо, ваги моделі для цього кроку не потрібні. Довжини включають passage: і спеціальні токени. Ліміт із sentence_bert_config.json — 512. Ціль вікна — 300, перекриття — 40 токенів. Перевищень ліміту — 0.

| Джерело | Fixed, чанки | Section, чанки | Fixed, середня/максимальна довжина | Section, середня/максимальна довжина | Цілі блоки fixed / section |
|---|---:|---:|---|---|---|
| Nell Vey, HTML | 2 | 6 | 287 / 292 | 91.7 / 159 | 15 / 15 |
| Borrowed Echo Booth, HTML | 3 | 7 | 255.3 / 292 | 100.3 / 208 | 18 / 19 |
| At the Hour of Death, PDF | 13 | 29 | 276.6 / 292 | 109.7 / 266 | 57 / 66 |

Залишено section-v1. На 32 джерелах він дає 943 чанки та 3144 цілком доступні в одному чанку блоки проти 351 чанка і 2998 блоків у fixed. Fixed розрізає один заголовок Borrowed Echo Booth, а в At the Hour of Death — один елемент списку й 13 абзаців. Section зберігає всі ці блоки. Ці вимірювання описують структурні межі, семантична оцінка розривів фактів потребує окремої ручної розмітки. Короткі секції збільшують кількість чанків. Довгі блоки отримують токенові вікна, решта пакується за межами розділу й сторінки.

[Повне порівняння](results/hw2/chunking_comparison.json) містить мінімальну, середню та максимальну довжину, розрізані блоки за типом і цитованість для кожного документа. Команда --verify перевірила точний round-trip усіх 943 цитат за offsets, унікальність chunk_id, відповідність збереженим артефактам і побайтову стабільність повторної збірки. Додатково перевірено HTML-навігацію, anchors, списки, зв’язки заголовків таблиці з рядками, soft-hyphen і ліміт токенізатора.


### HW2: локальна відповідь · 26.11.2026

Після [налаштування](docs/HW2_ANSWER.md) працює `uv run --project hw2 --locked python -m hw2 demo`.
Обрана hybrid_rerank (20 → 5), точний packed context, локальний qwen2.5:3b через OllamaProvider. Окрема RAG-схема повертає answered/insufficient_evidence; citations формує код зі збережених метаданих. CLI question підтримує document/adventure/source/version scopes.

Факти пілоту — короткі дослівні витяги мовою джерела, оформлення та відмова українською. Це обмеження запроваджено після реальної помилки перекладу, яку пропустив суддя: [prompt changelog](prompts/hw2/RAG_CHANGELOG.md). Семантичний виклик перевіряє підтримку й релевантність; substring не є доказом. Evidence cap 2000 за консервативною UTF-8 byte upper bound, вікно 8192, резерв виходу 768. Журнали містять точні IDs, skips, payload та фактичне usage. Платних викликів немає; фінальна якість RAG ще не оцінена.

### HW2: кандидати held-out answer test

[20 кандидатів і ручний перегляд](evals/hw2/answers/README.md): 12 звичайних, 4 пастки та 4 запитання без відповіді. Усі ans01–ans20 pending. Версійна пастка ans16 додатково потребує схвалення нових авторських DM-нотаток та окремого оновлення corpus/index. Валідатор і перевірки ізоляції gold працюють офлайн; freeze і фінальний прогін ще не виконані.


<a id="hw2-quickstart"></a>

## Homework 2 — quickstart і підсумок 30.11.2026

Цей розділ описує **чинний HW2**; попередні HW2 pending-нотатки вище — історія. HW1-команди й результати збережено: старий extraction launcher знаходиться в розділі [«Дійсний однокомандний online run після setup»](#дійсний-однокомандний-online-run-після-setup). Не запускайте bare `main.py` для RAG — він належить старому платному/локальному extraction experiment.

### Setup та одна команда demo

Потрібні Python 3.12, uv, інтернет для першого отримання public inputs/weights і локальний Ollama **0.40.13**. HW2 має незалежний `hw2/uv.lock`; root lock/workspace не змінюється. Для відтворення всі reviewed HW2 файли мають бути у checkout; [передумови публікації](docs/HW2_SUBMISSION.md).

```powershell
uv sync --project hw2 --locked
uv run --project hw2 --locked python -m evals.hw2.ci prepare
```

`prepare` отримує approved publisher PDFs/tokenizer/ONNX weights, перевіряє SHA-256, source/chunk mappings, approvals/freeze, будує або завантажує тільки сумісний Qdrant/BM25 index. Missing inputs/labels/невідповідний hash — помилка, не fallback на старий corpus.

Запустіть **локальний** Ollama (`ollama serve` в окремому терміналі, якщо service ще не працює), потім:

```powershell
ollama pull qwen2.5:3b
uv run --project hw2 --locked python -m evals.hw2.ci profile
```

Profile вимагає exact model digest `357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b` і runtime, що збігається з calibration. Інший тег/байти не замінюються автоматично. Не потрібні платні API keys. Для чистого Linux/Docker runner є [точна команда і pinned image](docs/HW2_CI.md).

**Одна перевірена команда з кореня після setup:**

```powershell
uv run --project hw2 --locked python -m hw2 demo
```

Локально 30.11.2026 отримано `answered`: “The square beside the ledger entry means freight”, чанк `chunk_c347c9b872119b746e2e133b`; [реальний demo log](results/hw2/answers/20261130T161743Z_bedd7789.json). Цитата веде до авторської DM-нотатки Nell Vey, `The second-bell crossing`, HTML `#second-bell-crossing`. Demo не гарантує правильності довільного питання: held-out gate наразі **incomplete / below threshold**. Якщо `uv` не у PATH, у цьому Windows workspace використайте `.\.tools\bin\uv.exe`.

### Корпус, acquisition і provenance

[sources.jsonl](data/hw2/sources.jsonl) містить source type, locator, SHA-256, title, logical document_id, adventure_group, version/date та докази publication/reproduction status. 30 перевірених повних publisher PDFs отримуються із зафіксованих URL через `python -m hw2.sources --fetch --require-gate`; downloader звіряє bytes. Чотири approved HTML-файли представляють три логічні авторські нотатки, оскільки Lantern Quay 1.0/2.0 — одна нотатка з двома редакціями. Разом індексуються **33 логічні документи / 34 редакції / 949 чанків**. Дві Markdown позиції inventory не індексуються в цьому PDF/HTML кроці. [Coverage](results/hw2/corpus_v2_20261129/source_coverage.json).

HTML створено з допомогою AI та переглянуто власником, а не знайдено як незалежні офіційні документи. Авторські схвалення прив’язані до raw hashes; старий напис pending усередині frozen Lantern HTML історичний. Невідомі URL/ліцензії не вигадуються. HW1 excerpts і extraction predictions не є source truth; старі PDFs з невизначеними правами виключені з public HW2, не видалені та не перепубліковані цим кроком.

### Chunking: вимірювання та вибір

Заморожені [manifest](data/hw2/manifest.jsonl) і [chunks](data/hw2/chunks.jsonl) зберігають offsets normalized text, raw/normalized hashes, stable IDs, PDF pages від 1 або HTML anchors, title, section/fallback label, document/version/group. Повторна збірка й citation round-trip перевірені; дедуплікація normalized hashes з alias trail, не raw hash під виглядом normalized. Списки/таблиці/заголовки не відновлюються здогадками; ambiguity flags зберігаються.

Початкові fixed windows ~300 tokens / overlap 40 порівняно із section/room-first та windows лише для oversized sections. [Повне вимірювання `corpus_v2_20261129`](results/hw2/corpus_v2_20261129/chunking_comparison.json):

| Реальне джерело | Fixed: чанків; min/mean/max tokens | Section: чанків; min/mean/max tokens | Розірвані blocks fixed → section |
|---|---|---|---|
| Nell Vey, HTML | 2; 282/287/292 | 6; 15/91,67/159 | 2 paragraphs → 0 |
| Borrowed Echo Booth, HTML | 3; 182/255,33/292 | 7; 15/100,29/208 | 1 heading + 2 paragraphs → 0 |
| trilemma_56, PDF | 12; 97/275,75/292 | 61; 5/50,23/293 | 1 heading + 3 list items + 13 paragraphs → 0 |

Обидві політики мають citable offsets/round-trip і нуль перевищень embedding limit 512. Обрано **section-v1**, бо зберігає room/section boundaries та complete blocks (для trilemma_56 117/117 проти 112/117). Це структурне обґрунтування, не доказ кращої answer accuracy: section policy створює багато коротких чанків, більший metadata overhead і може погіршувати packing. Порівняння не рахує split facts як незалежні документи.

### Пошук і питання зі scope

CPU embeddings: `intfloat/multilingual-e5-small@614241f622f53c4eeff9890bdc4f31cfecc418b3`, `query: ` і `passage: `, без silent truncation. Embedded Qdrant persistent vectors + BM25, RRF і справжній multilingual CrossEncoder `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1@1427fd652930e4ba29e8149678df786c240d8825`. Обраний hybrid_rerank: candidate pool 20, top 5; [strategy/index fingerprint](results/hw2/corpus_v2_20261129/selected_strategy.json). Cache/weights/index binaries не входять до Git.

```powershell
uv run --project hw2 --locked python -m hw2 question "Що означає квадратна позначка в журналі Nell Vey?" --document-id dm_redwater_nell_vey --version 1.0
uv run --project hw2 --locked python -m hw2 question "Що відомо про Nell Vey?" --adventure-group pdf_ed1f6f3fe3a8590a550a --source-type html
```

Значення group потрібно звірити з manifest: невідомий scope повертає порожні matches без розширення. Для конкретної нотатки/епізоду використовуйте `document-id`, а не лише спільну group. Explicit version має пріоритет; default current потребує явного supersession metadata. Answerer використовує тільки реально packed chunks, розкриває metadata цитат у коді й повертає українську відмову за браком evidence. Runtime JSON не приймає expected answers/manual labels.

### Evals і поточний статус

```powershell
uv run --project hw2 --locked python -m evals.hw2.e2e
```

Це справжній локальний retrieval → packing → generation → deterministic scoring → calibrated judge → threshold gate для 20 reviewed held-out questions; не offline replay. Exit 0 — pass, 1 — quality failure, 2 — incomplete/помилки. Не повторюйте `--freeze`: reviewed freeze вже створено. [12 retrieval labels](evals/hw2/retrieval/questions.jsonl), [20 answer labels](evals/hw2/answers/candidates.jsonl), [calibration verdicts](evals/hw2/judge_calibration/human_reviews.json).

Фактичний [run 20261130T095555Z_414dbecb](results/hw2/e2e_v2/20261130T095555Z_414dbecb/report.json): 20 generation records, 19/20 scoring, binary quality 7/20, facts 2/19, coverage 3/15, faithfulness 1/6 assessed claims; 3 answer errors та 1 judge error. Retrieval required-fact recall 18/19 не означає таку саму якість відповіді. Calibration agreement 12/14 — tuning на тому самому наборі; answerer і judge спільні, qwen2.5:3b. [REPORT](REPORT.md#hw2-report) містить знаменники й п’ять фактичних помилок.

[CI workflow](.github/workflows/hw2-evals.yml) використовує ті самі реальні evals, read-only permissions, bounded timeouts і failure artifacts; **remote run 46543571118: failure / grade_failed / exit 1**, 20/20 scored, execution errors 0; [метрики й докази](docs/HW2_REMOTE_RUNS.md). [CI instructions](docs/HW2_CI.md), [submission checklist і git-команди](docs/HW2_SUBMISSION.md).

HW2 — local-only: зовнішня API-плата $0, compute має невиміряну вартість. Платного answer profile не вимірювали, тому немає обґрунтованої ціни за 1000 paid questions. HW1 gpt-4o-mini extraction result/cost не є RAG benchmark.

**Оновлення 01.12.2026:** поточний runtime — answer_v8, freeze/protocol v4. На тих самих 14 development/calibration запитаннях exact fact matches зросли з 2/19 до 7/19, answerable coverage — з 5/12 до 8/12; негативні контролі 2/2, execution errors 0. Реальне `uv run --project hw2 --locked python -m hw2 demo` пройшло з цитатою. Gold і thresholds незмінні. Remote held-out v4 завершено: 20/20 scored, 0 execution errors, шість quality failures; judge залишається ненадійним. [Актуальний remote звіт](docs/HW2_REMOTE_RUNS.md). [Повні порівняння, команди, регресії та обмеження](docs/HW2_PACKING_COMPLETENESS.md). Історичні результати вище збережено.

# HW3 — локальний agent project

Окремий Python 3.12 проєкт із pinned MCP SDK. Реалізовано native search, stdio notebook,
bounded agent loop і session memory. Актуальні setup, demo, виміряні обмеження та
submission status — у [кореневому README](../README.md). Команда без `demo` нижче
перевіряє структуру плану оцінювання й SHA-256 успадкованих матеріалів.

Поточний coordinator: [runtime_agent.py](runtime_agent.py), спільний для CLI/demo/evals.
Notebook tools реалізовані через actual stdio MCP v3; search output має
[контракт 4.1](../prompts/hw3/tools/v4_1/DESCRIPTIONS.md). Explicit provider selection:
`HW3_PROVIDER=ollama|openai`; автоматичного paid fallback немає.
Актуальні full-suite результати: [REPORT](../REPORT.md), working/committed checks:
[six-step evidence](../docs/hw3/SIX_STEP_ITERATION.md).

Запуск із кореня **цього worktree**, не з батьківської робочої копії:

```powershell
uv sync --project hw3 --locked --offline
uv run --project hw3 --locked --offline python -m hw3
uv run --project hw3 --locked --offline python -m unittest discover -s hw3/tests -v
```

Власні [pyproject.toml](pyproject.toml) і [uv.lock](uv.lock) не підключають
HW1/HW2 залежності. Python 3.12 має бути встановлений локально для offline setup.
Перевірка не імпортує HW1/HW2, не будує індекс і не викликає моделей.

## Історичні нотатки кроків реалізації

Нижче збережено опис проміжних станів; формулювання «ще немає» або «наступний крок»
стосуються відповідного історичного етапу, не поточної реалізації.

Початкова архітектура для наступного кроку: обмежений coordinator → read-only
retrieval adapter до HW2 → перевірка evidence/citations → відповідь; окремий
інтерфейс campaign state із підтвердженням запису та ізоляцією сесій.
Read tool використовує HW2 `hybrid_rerank`, pool=20, top_k=5 через окремий worker.
Thresholds релевантності/відмови не калібровані.

[План оцінювання](../evals/hw3/README.md), [чернетка prompt](../prompts/hw3/system_v1.txt),
[база](../docs/hw3/base.json), [докази](../docs/hw3/DEVELOPMENT_EVIDENCE.md),
[рефлексія](../docs/hw3/REFLECTION_JOURNAL.md).

Приватні sessions, memory, SQLite, traces та tool payloads зберігати лише в
`hw3/runtime/` (Git ignored). Справжні `.env` також ignored; credentials не потрібні.
До tracked evidence додавати тільки перевірені знеособлені підсумки.

Початкові 18 сценаріїв схвалені Roman у журналі 2026-12-04; статус їх виконання
залишається `pending`. Наступний перегляд стосується нових контрактів інструментів.

## Search tool і контракти v1.0.0

Англомовні описи та шість строгих схем: [tools/v1](../prompts/hw3/tools/v1/DESCRIPTIONS.md).
[Changelog](../prompts/hw3/tools/CHANGELOG.md). Контракти `get_session_note` та
`save_session_note` визначені, але їхніх реалізацій або MCP-реєстрації ще немає.
Поточний API для наступного MCP adapter: `SearchAdventure.search_adventure(arguments)`.
Створюйте один context manager `SearchAdventure` на застосунок; він повторно
використовує worker, серіалізує запити й закриває його при виході.

Чисте налаштування з кореня **цього worktree**:

```powershell
uv sync --project hw2 --locked
uv run --project hw2 --locked python -m evals.hw2.ci prepare
uv sync --project hw3 --locked
```

`prepare` завантажує approved inputs і pinned CPU weights та готує індекс;
це окрема setup-операція, її інструмент не запускає автоматично. Вона потребує
мережі при відсутності локальних файлів. Платних model calls немає.

Read-only запит із кореня:

```powershell
'{"query":"What does the square beside Nell Vey''s ledger entry mean?","filters":{"document_id":"dm_redwater_nell_vey"}}' | uv run --project hw3 --locked python -m hw3.search_adventure
```

HW3 запускає фіксований argv `hw2/.venv/<platform-python> -s -m hw3.search_worker`
з cwd у корені repo. Query/filters передаються лише через stdin JSONL, не shell
або аргументи запуску. Worker імпортує HW2 виключно у його окремому середовищі;
майбутні MCP-залежності HW3 не потрапляють у fingerprint HW2. Root/HW2/HW3
locks не змінено цим кроком. Потрібне стандартне середовище `hw2/.venv`,
створене locked sync; нестандартний UV_PROJECT_ENVIRONMENT тут не підтримується.

Відсутнє setup повертає структуровану помилку з двома командами підготовки.
Відповідь містить максимум 5 literal excerpts до 2400 символів із chunk IDs,
назвами, версіями, sections/anchors або PDF pages. Відповіді HW2 та benchmark
labels не читаються runtime-шляхом. Локальні embedding/reranker inference
потрібні для реального retrieval; зовнішні моделі не викликаються.


## Single-agent loop

Реалізовано bounded native-tool loop із локальним Ollama adapter.
[Ліміти, логи й фактичний невдалий capability smoke](../docs/hw3/AGENT_LOOP_EVIDENCE.md).
Типова локальна модель — `qwen3-hw4-instruct:4b`. [Підготовка моделі](../hw4/DEPLOYMENT.md).

```powershell
uv run --project hw3 --locked python -m hw3.agent "Привіт!" --model qwen3-hw4-instruct:4b
uv run --project hw3 --locked python -m hw3.agent --help
uv run --project hw3 --locked python -m unittest discover -s hw3/tests -v
```

Звичайний agent запуск виконує локальні model calls; `--help` лише показує параметри.
Повторний live capability smoke — окремий явний запуск:

```powershell
uv run --project hw3 --locked python -m hw3.capability_smoke
```

Smoke не є offline test і не перемикає модель. Runtime events пишуться тільки
в ignored `hw3/runtime/events/`; hidden reasoning і тексти користувача не логуються.
Read/write session tools вимкнені до наступного approval/MCP кроку.

## Перевірка встановленої qwen3:4b

[Фактичні результати й обмеження профілів](../docs/hw3/QWEN3_VALIDATION.md).
Smoke тепер підтримує явний вибір моделі та ліміти:

```powershell
uv run --project hw3 --locked python -m hw3.capability_smoke --model qwen3:4b
```

Це реальні локальні model calls. `--thinking default|off|on` передає бажаний
режим; він не гарантує, що модель/runtime можуть вимкнути thinking. Локальний
`/api/show` перевіреної qwen3:4b оголошує лише `true`. Перші спроби з 768 output
tokens завершилися `model_output_limit`; сама наявність tools у metadata не
означає, що наш повний agent workflow уже працює.

Мінімальний native-tool probe **пройшов** із qwen3:4b:
[результат і межі висновку](../docs/hw3/NATIVE_TOOL_COMPATIBILITY.md).
Він не використовує HW2: перевіряє synthetic read-only tool і точне повернення
значення після tool feedback. Для явного повтору локальних model calls:

```powershell
uv run --project hw3 --locked python -m hw3.native_probe --model qwen3:4b
```

Компактна версія інструкцій доступна через `--prompt-version v2` в agent і
capability_smoke. Вона не змінює строгих schemas або default v1.
[Два реальні прогони compact retrieval](../docs/hw3/COMPACT_RETRIEVAL_EVIDENCE.md)
з 1024/2048 output tokens завершилися model_output_limit до виконання пошуку;
v2 поки експериментальний, не підтверджений робочий профіль.

[Мінімальний probe зі справжнім search_adventure](../docs/hw3/REAL_RETRIEVAL_PROBE.md)
підтвердив native call, схему й отримання п'яти фрагментів; фінальний model turn
вичерпав output budget. Явне відтворення без загального agent prompt:

```powershell
uv run --project hw3 --locked python -m hw3.retrieval_probe
```

Компактне пакування та окремий final budget дали успішний реальний minimal retrieval
roundtrip: [звіт і мовний недолік відповіді](../docs/hw3/PACKING_FINAL_BUDGET.md).
Відтворення (локальні model calls):

```powershell
uv run --project hw3 --locked python -m hw3.retrieval_probe --feedback compact_v1 --final-output-tokens 1536 --final-timeout 105
```

У загальному agent/capability_smoke доступні `--feedback compact_v1`,
`--final-output-tokens 1536`, `--final-model-timeout 105`. Новий бюджет діє після
tool attempt і входить у загальний reservation/deadline; він не додає безкоштовних
turns або retries. Default `full` і успадкування звичайного output/time budget
збережено. Повний автономний agent live із цими параметрами ще не оцінювали.


### Host confirmation demo

Інтерактивне демо без записів: `python -m hw3.confirmation --demo` з кореня worktree.
Використовуйте лише вигадані дані. Enter скасовує; схвалення потребує окремої
команди з operation ID та preview nonce. Докладніше:
[confirmation flow](../docs/hw3/CONFIRMATION_FLOW.md),
[save contract v2](../prompts/hw3/tools/v2/DESCRIPTIONS.md).
Save tool у загальному agent loop залишається вимкненим до MCP-кроку.


### Session notes via stdio MCP (step 5)

З кореня worktree: `uv sync --project hw3 --locked`, потім
`uv run --project hw3 --locked python -m hw3.notes_client --sandbox-campaign A`.
Для іншої кампанії — `B`. Команди `create`/`read`; create вимагає явного CLI
схвалення й записує лише sandbox SQLite у ignored `hw3/runtime/sandbox-notes/`.
Ключі та proof не виводяться. Повторний запуск зберігає попередні нотатки.
Старе confirmation --demo залишається без записів.

[Запуск, обмеження та докази](../docs/hw3/MCP_SESSION_NOTES.md),
[актуальні session contracts v3](../prompts/hw3/tools/v3/DESCRIPTIONS.md).
`ToolHost` об'єднує native search і SDK MCP client; існуючий retrieval-only agent
залишається без автоматичних записів. Для тестів тепер потрібне HW3 середовище:
`uv run --project hw3 --locked python -m unittest discover -s hw3/tests -q`.


### Shared tool failure boundary

[Failure policy, exact commands and evidence](../docs/hw3/FAILURE_BOUNDARY.md).
Native search і MCP notes використовують спільні typed categories, validation,
deadlines та finite transient-only retries. Write uncertainty не породжує нового
operation ID: exact approved replay або unknown_write + stop.

Offline verification: `python -m evals.hw3.failure_check --all` у HW3 середовищі.
Runner друкує pass/fail і новий sanitized evidence JSON; існуючі результати не перезаписує.
Ручний sandbox fault demo: `python -m hw3.notes_client --sandbox-campaign A --FAULTS disconnect_after_commit`.
Без --FAULTS ін'єкції вимкнені. Для запису все одно потрібне явне CLI-схвалення.


### Agentic synthetic overlay RAG

[Flow, synthetic records, contracts and tests](../docs/hw3/AGENTIC_OVERLAY_RAG.md).
Read-only `hw3.overlay_agent` adds a tiny independent campaign-A lexical collection,
scoped version sibling lookup and one planner follow-up. Existing HW2 corpus/gold,
prompts/indexes and native worker stay unchanged. Overlay claims are explicitly
synthetic and never attributed to the published adventure. Handout requests are inert.

Offline verification: `python -m evals.hw3.overlay_check --all` in the HW3 environment.
It prints actual results and a new evidence filename. This does not call a model.


### Bounded session memory and explicit feedback

Пам’ять — лише RAM для trusted principal/session/campaign: recent turns до 2048
conservative token units (UTF-8 bytes із JSON framing), structured summary до 768.
Summary містить selected adventure, bounded entity/source hints і preferences;
це не evidence, permission чи pending confirmation. Кожна відповідь заново
перевіряє джерела, доступ і версії. `/reset`, campaign switch і process exit
очищають пам’ять; після 15 хв inactivity вона логічно expires і очищається при
наступному доступі. Старі response IDs після цього не працюють.

Явна команда `/feedback RESPONSE_ID one_sentence` застосовує стиль до наступної
порівнюваної відповіді цієї сесії; `default` скасовує його. Essential facts і citations
зберігаються. User corrections не редагують факти та не дозволяють приватні записи.

Відтворюваний **synthetic before → feedback → after → fresh-session control**:

```powershell
.\hw3\.venv\Scripts\python.exe -m unittest hw3.tests.test_session_memory.MemoryTests.test_feedback_next_answer_and_fresh_control -v
.\hw3\.venv\Scripts\python.exe -m evals.hw3.memory_check --all
```

Цей тест offline/scripted: перевіряє однакові sources/citations, one-sentence uptake
лише у поточній сесії та default style у fresh control. Повний transcript:
[offline evidence](../docs/hw3/evidence/memory_offline_20261206_final.json).
[Retention policy, CLI and local-model demonstration](../docs/hw3/SESSION_MEMORY.md).


Фактичний **real-local** transcript також отримано:
[before / feedback / after / fresh control](../docs/hw3/MEMORY_LIVE_TRANSCRIPT.md).
`qwen2.5:3b`, compact v3, synthetic-only handout, 63.375 s; той самий source і
повні citations у всіх відповідях, fresh control лишився default. Preference
застосовує host renderer після перевірки fresh evidence, не навчання ваг моделі.
Складніші невдалі профілі qwen3/qwen2.5 збережено окремо; цей успіх стосується
описаного clue-only сценарію. Фінальні offline checks: **125 passed**,
[evidence](../docs/hw3/evidence/memory_offline_20261206_validated.json).

Виконуваний HW3 task set і deterministic evaluator: [інструкції, coverage та exact commands](../evals/hw3/README.md).
22 рядки guide → 29 варіантів; gold окремо; 25 нових offline tests + 125 regression tests пройшли.
Behavioral run із локальною моделлю запускається окремо; notebook fixtures ще потребують людського review.

# OpenAI experiment profile — 2026-12-07

Користувач явно дозволив платні виклики лише для цього експерименту із загальним лімітом **$1**. Adapter використовує фіксований `gpt-4o-mini-2024-07-18` та `https://api.openai.com/v1/chat/completions`, без автоматичної заміни провайдера чи моделі. API key не виводиться й не записується в артефакти. Порядок пошуку ключа: `OPENAI_API_KEY` у process environment, `.env` цього worktree, потім `.env` основного repository. Реальні `.env` не входять у Git. Для цього запуску використано вже наявний локальний файл; adapter не додає ключ до environment дочірніх tools.

## Контракти та транспорт

`hw3/openai_adapter.py` перетворює native function calls у чинний внутрішній формат і зберігає `tool_call_id` під час передачі validated result назад. `parallel_tool_calls=false`; жодних автоматичних HTTP retries. Якщо host зупинив обробку кількох calls, незапущений call отримує явний transport result «не виконано», без fabricated evidence чи receipt. Strict final JSON Schema застосовується лише до final/repair turns; локальні length limits лишаються чинними, навіть коли API schema використовує сумісну підмножину JSON Schema.

Prompt v3, gold, task limits і tool contracts не переналаштовувались під provider. Модель має context window 128000, локальний baseline мав 8192; це порівняння профілів, не ізольований експеримент лише з weights. Driver aggregate/output budgets незмінні. HW2 працює у своєму locked worker; notes — через SDK stdio MCP і temporary SQLite. Provider отримує лише повідомлення та результати інструментів, які host передає для відповіді. У цьому suite notebooks синтетичні; реальні приватні сесії не використовуються.

Залежності не додавались: HTTP transport — Python standard library. Усі три lock-файли залишені без змін. Ollama profile збережений.

## Бюджет

Durable SQLite ledger: `hw3/runtime/openai_20261207_1usd.sqlite3`, ігнорується Git. Один ledger спільний для smoke, diagnostic та обох full repeats. Не видаляйте й не перейменовуйте його для повторного запуску в межах цього дозволу.

Перед кожним request атомарно резервується верхня межа: **128000 input tokens за повним тарифом + max output tokens**. Суми зберігаються як цілі nano-USD, без floating-point порівняння з cap. Перевищення навіть потенційної суми зупиняє виклик до dispatch (`cost_budget`). Provider-reported usage звільняє лише підтверджену різницю; cache discount враховується лише за `cached_tokens` у response. Timeout, втрачена відповідь або невалідний usage залишають весь резерв зайнятим, зокрема після restart. Автоматично «повертати» цей резерв не можна.

Price basis: input **$0.15 / 1M**, cached input **$0.075 / 1M**, output **$0.60 / 1M**. Перевірено 2026-12-07 за [official model page](https://developers.openai.com/api/docs/models/gpt-4o-mini). Вартість обчислена з API usage за цими тарифами, не звірена з invoice. Hardware/electricity cost невідомий. [Official deprecations](https://developers.openai.com/api/docs/deprecations) указує shutdown цього snapshot на 2027-01-14; успішний виклик сьогодні не гарантує подальшу доступність.

## Фактично виконані команди

З кореня HW3 worktree у вже підготовленому Python 3.12 environment:

```powershell
.\hw3\.venv\Scripts\python.exe -m unittest hw3.tests.test_openai_adapter evals.hw3.tests.test_driver_iteration evals.hw3.tests.test_live_reporting -q
.\hw3\.venv\Scripts\python.exe -m unittest discover -s hw3/tests -q
.\hw3\.venv\Scripts\python.exe -m evals.hw3.paid_run --phase smoke
.\hw3\.venv\Scripts\python.exe -m evals.hw3.paid_run --phase diagnostic
.\hw3\.venv\Scripts\python.exe -m evals.hw3.paid_run --phase full
```

Offline: **26 tests OK / 5.653 s**, **147 tests OK / 15.449 s**. Початкова перевірка виявила 8 Windows cleanup errors через незакриті SQLite connections; виправлено явним `finally: close()` до першого платного виклику. Успішні тести перевіряють concurrent reservations, crash/restart budget, unknown usage, API call IDs, cache billing і відсутність dispatch після вичерпання cap. Вони використовують injected transport, не платні calls.

Перший smoke у мережево обмеженому процесі: `openai_transport_failure`, без отриманого usage; **$0.0198144** залишено в резерві. Повтор із дозволеним мережевим доступом пройшов actual native search roundtrip. Це окремі append-only runs; першу невдачу не переписано.

Smoke прочитав `dm_redwater_nell_vey`, edition `1.0`, HTML anchor `second-bell-crossing`, chunk `chunk_c347c9b872119b746e2e133b`. Фактичний supporting span: “The square beside the ledger entry means freight; a circle marks a passenger.” Відповідь українською передала обидва значення та cited chunk ID. Це ручна перевірка публічного уривка Codex, не human review Roman і не LLM judge для suite.

Повні результати, усі denominators, per-task usage, невдачі та фінальний budget ledger summary — у [REPORT](../../REPORT.md). Діагностика містить 5 заданих задач: Nell retrieval, notebook read, revisions before/after і feedback. Її results не додаються до full-suite denominator. Жоден outcome не переоцінюється заднім числом за новими aliases.

# Спільна обробка tool failures

`hw3/failure_boundary.py` повертає typed Outcome: category, validated data або
безпечний model_text, final_outcome, stop, attempts, correlation_id. Дані, що не
пройшли output schema, ніколи не повертаються як evidence. `invalid_input` отримує
короткий текст для виправлення аргументів моделлю. Порожній пошук визначається лише
за валідним results=[]; падіння процесу не означає відсутності доказів.

Категорії: invalid_input, access_approval_denied, no_evidence,
revision_idempotency_conflict, timeout, transient_transport_failure, permanent_failure.
Текстові шаблони й правила: [versioned prompt contract](../../prompts/hw3/FAILURE_BOUNDARY_CHANGELOG.md).

Native retrieval у `hw3.agent` і native/MCP виклики через `ToolHost` використовують
цю саму межу. `ResilientTools` відкриває справжній SDK connection на кожну MCP-спробу,
виконує initialize/list/call; повтор запису зберігає той самий immutable envelope,
operation ID, payload та signed proof. Новий operation ID автоматично не створюється.
Модель не формує receipts. Agent також відхиляє непідкріплену answer після tool call
без валідних citations; до моделі потрапляє error text, а не malformed output.

За замовчуванням host має 120 s на run, 30 s на один call включно з повторами,
6 загальних спроб і один retry. Agent використовує власні вже налаштовані run/tool
limits; `--tool-retries` (0..5) і `--tool-backoff` задають політику повторів.
Повтор і backoff не скидають deadline та витрачають той самий загальний бюджет.
Повторюються тільки timeout та відомі transient transport failures. Schema errors,
denial, conflict та невідомі помилки автоматично не повторюються.

У write timeout/disconnect результат може бути невідомим. У межах залишку бюджету
host перезапускає MCP та повторює точну схвалену операцію. Валідна початкова квитанція
підтверджує результат без другої мутації. Якщо це не вдалося (зокрема дозвіл уже
прострочений), DM бачить «Результат запису невідомий», run зупиняється. Подальша
відмова не спростовує можливий попередній commit. Новий запис як fallback заборонений.

## Точні offline-команди

Запускати з `C:\PROJECTS\r_d_course_DM_assistant\.worktrees\hw3-agent-system`:

```powershell
.\hw3\.venv\Scripts\python.exe -m unittest hw3.tests.test_failure_boundary -v
.\hw3\.venv\Scripts\python.exe -m unittest discover -s hw3/tests -q
.\hw3\.venv\Scripts\python.exe -m evals.hw3.failure_check --all
```

Остання команда друкує actual pass/fail, кількість тестів і шлях до нового JSON
evidence. Існуючі evidence не перезаписуються. Можна задати новий шлях `--output`.
Усі tests offline: моделей, платних API і root HW1 experiment немає. SQLite бази
тимчасові, з вигаданими нотатками; CLI approval імітується лише всередині tests.

## Ручний opt-in FAULTS

Без `--FAULTS` усі fault hooks вимкнено. Інтерактивний sandbox demo:

```powershell
.\hw3\.venv\Scripts\python.exe -m hw3.notes_client --sandbox-campaign A --FAULTS disconnect_after_commit
```

Виберіть create, введіть вигадані дані та окремо підтвердьте preview. Тут буде
**реальний sandbox commit**, аварійне завершення процесу до reply і replay з тим
самим ключем. Немає схвалення за замовчуванням. `--tool-retries 0` демонструє
unknown_write і зупинку, хоча нотатка могла бути записана.

Інші значення FAULTS: timeout, 429, 503, renamed_field, missing_field, none.
Список задає faults для послідовних спроб одного call; після списку — none.
429/503 — контрольовані transport simulations, не справжні HTTP-виклики.
renamed_field/missing_field спотворюють response перед boundary validation;
для write це також може залишити невизначений результат і зупинити run.
disconnect_after_commit застосовується тільки до write у реальному subprocess.
`--tool-timeout`, `--run-timeout`, `--tool-retries` обмежують demo.

Trace містить run/correlation/operation/attempt IDs, кількість спроб, категорію,
backoff, final outcome та причину зупинки. У ньому немає ключів, proof, title/body,
raw private notes або hidden reasoning. Вміст нотатки дозволено показувати лише як
результат явного read/preview користувачеві, не в telemetry.


## Фактична перевірка 2026-12-05

- Повний набір: **93 passed, 0 failures, 0 errors**, 15.686 s у запуску evidence runner; серед них 18 нових failure tests.
- Точна виконана команда: `.\hw3\.venv\Scripts\python.exe -m evals.hw3.failure_check --all --output docs/hw3/evidence/failure_boundary_20261205.json`.
- [Збережений evidence](evidence/failure_boundary_20261205.json): recovered disconnect — 2 attempts, 1 committed write, original receipt; terminal disconnect — 1 attempt, unknown_write, stop=true. Malformed response і permanent denial не повторюються; timeout не стає no_evidence; 503 recovered після bounded backoff.
- Bootstrap: 20 inherited files verified. SHA-256 усіх трьох locks збігається з попереднім MCP evidence. Model calls: 0.
- Для повторного запуску не використовуйте вже зайнятий --output: пропустіть цей параметр або задайте нове ім'я. Старі докази збережено.

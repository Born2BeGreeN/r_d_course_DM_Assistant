# Session notes через MCP

Додано один custom stdio-сервер для `get_session_note` і `save_session_note`.
`search_adventure` залишається native через HW2 worker; його код і контракти незмінні.
MCP SDK `1.26.0` зафіксовано в окремому HW3 lock. HW1/HW2 locks не змінено.

## Запуск sandbox

З кореня worktree `.worktrees/hw3-agent-system`:

```powershell
uv sync --project hw3 --locked
uv run --project hw3 --locked python -m hw3.notes_client --sandbox-campaign A
```

Для іншої ізольованої кампанії змініть A на B. Кампанію вибирає CLI launcher;
tool arguments не можуть її перевизначити. Principal — `sandbox-principal`.
Вводьте лише вигадані дані. База: `hw3/runtime/sandbox-notes/notes.sqlite3`,
виключена з Git. Повторний запуск зберігає попередні нотатки.

`create` запитає title/body, покаже точні campaign/title/body у JSON і вимагатиме
окрему команду APPROVE з ID та nonce. Enter/CANCEL скасує; default approval немає.
Після схвалення цей launcher **дійсно створює sandbox-нотатку** через MCP і показує
квитанцію з note_id. `read` читає за цим ID лише в обраній кампанії. Старе
`python -m hw3.confirmation --demo` залишається демонстрацією без запису.

## Межі інтеграції

[notes_client.py](../../hw3/notes_client.py) використовує SDK stdio_client,
контекст ClientSession, initialize, list_tools і call_tool з host metadata.
[tool_host.py](../../hw3/tool_host.py) об'єднує native search та два MCP tools;
write проходить через CLI gate. Існуючий retrieval-only `hw3.agent` не отримав
автоматичних записів: для цього кроку інтеграцію перевірено на host/CLI рівні,
без викликів моделей. `model_tools()` повертає схеми без proof/operation_id.

[notes_server.py](../../hw3/notes_server.py) читає proof із request metadata,
сам перевіряє підпис і scope. [note_store.py](../../hw3/note_store.py) атомарно
зберігає нову нотатку й durable receipt. Під час транзакції перевіряється SQLite
approval ledger, який оновлює [persistent_confirmation.py](../../hw3/persistent_confirmation.py).
Скасування/редагування і commit серіалізовані одним SQLite write lock.
Вже завершений commit скасування не відкочує.

Ключ випадковий, у пам'яті launcher; передається серверу через environment,
proof — через SDK metadata. Вони не потрапляють до model arguments або trace.
Після перезапуску launcher ключ змінюється: старий proof не працюватиме. Перезапуск
лише MCP-сервера під тим самим trusted session дозволяє повтор із чинним proof.
Після timeout не створюйте новий operation ID автоматично. Exact retry із чинним
дозволом повертає стару квитанцію; після expiry потрібне ручне з'ясування результату.

Переглянути: [контракт v3](../../prompts/hw3/tools/v3/DESCRIPTIONS.md),
[process-boundary tests](../../hw3/tests/test_notes_mcp.py),
[фактичні результати](evidence/mcp_session_notes_20261205.json).
Тести використовують справжній SQLite у тимчасовій директорії та окремі процеси,
але дії людини імітуються. Це не human approval у reflection journal.
Тест втрати відповіді імітує втрату на host після фактичного MCP commit;
це не мережевий fault injection. Тест rollback викликає помилку SQLite trigger
між вставкою нотатки та квитанції й перевіряє збереження попередньої нотатки.

SDK API звірено з [офіційним кодом client v1.26.0](https://github.com/modelcontextprotocol/python-sdk/blob/v1.26.0/src/mcp/client/session.py)
та [server v1.26.0](https://github.com/modelcontextprotocol/python-sdk/blob/v1.26.0/src/mcp/server/lowlevel/server.py),
а також із фактично встановленою версією.

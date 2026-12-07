# Search tool · 2026-12-04

Гілка `hw3-agent-system`, worktree `.worktrees/hw3-agent-system`, база
`ae1a3b55bdb37dd60694add67cc3e767e3f62ac3`. Попереднє людське схвалення в
REFLECTION_JOURNAL збережено; нові людські поля порожні.

Реалізація: `hw3/search_adventure.py` (client/context manager),
`hw3/search_worker.py` (fixed-argv JSONL worker), `hw3/contracts.py`
(strict validation для використаної підмножини JSON Schema, без нових dependencies).
Шість input/output schemas та англомовні описи винесено в
`prompts/hw3/tools/v1/`; версія 1.0.0 і changelog у `prompts/hw3/tools/CHANGELOG.md`.
`get_session_note` і `save_session_note` мають лише контракти, без реєстрації,
storage або удаваних успішних виконань. MCP server ще не реалізований.

Worker із кореня repo викликає рівно
`Search.query(text, filters=filters, mode="hybrid_rerank", top_k=5, candidates=20)`
і проєктує поле `results`. Повторні запити використовують той самий `Search`;
при EOF/finally виконується `close`. Timeout не запускає автоматичний повтор.
При примусовому kill завислого процесу Python cleanup не гарантований;
операційна система звільняє handles. Qdrant відкриває локальне сховище і lock,
але код не має операцій index rebuild/upsert/delete.

Фіксований executable належить `hw2/.venv`; аргументи запиту ніколи не потрапляють
у argv чи shell. HW3 не імпортує HW2 у власний процес. Окремі залежності HW3/MCP
не змінюють HW2 fingerprint. Runtime не імпортує evals, не читає labels,
не викликає answerer/judge і не зберігає запити. Evidence нижче збережено окремим
development-кроком тільки для публічної авторської нотатки.

## Setup та перевірки

Задокументовано чисте setup у hw3/README.md:

```powershell
uv sync --project hw2 --locked
uv run --project hw2 --locked python -m evals.hw2.ci prepare
```

У цьому кроці `prepare` не запускався: для реального retrieval скопійовано наявні
ignored weights/tokenizer та лише потрібний індекс із основної робочої копії.
Спроба offline sync виявила відсутній cached PyMuPDF. Звичайний locked sync
завантажив відсутні packages і завершився успішно: 44 resolved, 42 installed.
Це setup download, не зовнішній model call. Доступ до локального індексу потребував
дозволеного виконання поза sandbox; джерело копіювання не змінювали.

uv 0.13.12 використано з локального ignored `.tools/hw3-bootstrap`; Python 3.12.15.
Root, HW2 і HW3 pyproject/locks залишилися незмінними.

`python -m unittest discover -s hw3/tests -v`: **13/13 OK** (3 попередні + 10 нових).
Перевірено точні kwargs і читання `results`, reuse/close, HTML/PDF locators,
ліміти результатів і excerpts, unknown fields, типи, oversized input, duplicate
JSON keys, note schemas, missing setup, scope/512-token errors, empty results,
malformed output, фіксований argv та timeout. Перший прогін виявив помилку
обробки enum без maxLength; її виправлено перед успішним повтором.
Це mock contract tests, не виконання 18 агентних сценаріїв; вони досі pending.

`python -m hw3`: bootstrap_valid, 20 inherited hashes збігаються.
`git diff --exit-code HEAD`: exit 0, жодних змін успадкованих tracked файлів.
Основну робочу копію, ручні labels, workflow, історичні results і PDFs не редагували.

## Реальний read-only lookup

[Повний результат](evidence/search_nell_20261204.json),
[звірка джерела](evidence/search_nell_source_check_20261204.json).
Запит: `What does the square beside Nell Vey's ledger entry mean?`
Scope: `document_id=dm_redwater_nell_vey`. Реальний локальний E5 + CrossEncoder,
п'ять фрагментів; без генерації відповіді. Повернутий index_id:
`9bc57fcd186681ed38f61639c66d63e7a501c67451606c77860560c8ac000ff4` —
той самий, що у selected_strategy HW2.

Перший chunk: `chunk_c347c9b872119b746e2e133b`, версія `1.0`.
Джерело: `data/hw2/html/redwater-nell-vey.html`, section **The second-bell crossing**,
anchor **second-bell-crossing**. В оригінальному HTML прочитано:

> The square beside the ledger entry means freight; a circle marks a passenger.

Отже, квадрат означає **вантаж**, коло — **пасажира**. Це висновок із прочитаного
джерела, а не HW2 generated answer. Excerpt точно дорівнює frozen chunk text;
raw HTML SHA-256 `f8c62208554cd83212d1b5a698c33b4f50b36024eda6a2fd75f5da7108b58f63`
збігається з метаданими chunk. JSON bytes результату також зафіксовано hash у receipt.

Наступна ручна дія: переглянути контракти v1.0.0 і новий запис журналу рефлексії.
Подальша реалізація пам'яті потребує session authorization, confirmation binding,
atomic storage та idempotency згідно з визначеними контрактами.

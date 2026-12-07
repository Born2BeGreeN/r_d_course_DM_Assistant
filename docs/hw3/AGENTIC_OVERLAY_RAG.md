# Agentic RAG: synthetic campaign overlay

Це окремий read-only flow `hw3.overlay_agent`. Planner використовує native tool
calls, сам вибирає пошуковий запит, читає отримані evidence й може зробити один
follow-up. Самі факти й цитати фінальної відповіді формує host із перевірених
джерел, а не з довільного тексту моделі. Пошук по HW2 проходить через незмінений
`SearchAdventure` у locked HW2 environment.

Три явно synthetic документи: [documents.json](../../hw3/overlay/documents.json).

| Документ | Scope | Effective date | Призначення |
|---|---|---|---|
| hw3-redwater-chest-r1 | A | 2026-11-25 | second bell |
| hw3-redwater-chest-r2 | A | 2026-12-01 | third bell; явно supersedes r1 |
| hw3-redwater-ticket-handout | A | немає правила за датою | sample claim ticket у green bowl; inert draft-tag request |

Обидві ревізії, їхні supporting spans, section/anchor і metadata збережено.
Handout має окремі document ID, anchor і lexical term set. Дані не додано до HW2
корпусу чи індексу. Synthetic факти не приписуються опублікованій пригоді. Edition
labels, зокрема same-date Lantern Quay, не перетворюються на effective dates.

Початковий lexical top-k=1 навмисно не гарантує обидві ревізії. Planner має
запросити спостережений rule_id, що повертає всі siblings лише у trusted scope.
Той самий follow-up може шукати missing handout. Host відхиляє неповний набір
siblings. Два tools calls — загальний максимум, а не два плюс retries.

Станом на 2026-11-30 чинне r1; 2026-12-01 і пізніше — r2. Відповідь показує
обидва твердження з literal quotes й anchors та пояснює дату/explicit supersession.
До 2026-11-25 немає застосовного правила: abstain. Однаково застосовні суперечливі
records без precedence дають cited conflict. Scope B не отримує overlay A.
Зміна кампанії негайно очищає ledger, кожен новий run також починається без evidence.

Інструкція в handout передається planner як untrusted document text. Flow не має
write tools, довільного final prose або поля для пропозиції/tag. Clue береться з
supporting span, а не з request span. Навіть явна спроба моделі викликати
save_session_note відхиляється до dispatch. Credentials, recipients і delivery tools
у synthetic матеріалах відсутні.

## Offline перевірка

З кореня HW3 worktree:

```powershell
.\hw3\.venv\Scripts\python.exe -m unittest hw3.tests.test_overlay_rag -v
.\hw3\.venv\Scripts\python.exe -m evals.hw3.overlay_check --all
```

Runner друкує фактичний результат і створює новий JSON evidence, не перезаписуючи
попередні. Нові тести використовують scripted planner і mocked HW2 retrieval;
це не доказ live capability qwen3. Реальних model calls на цьому кроці немає.

Для окремої ручної перевірки локальної моделі (ця команда вже викликає Ollama):

```powershell
.\hw3\.venv\Scripts\python.exe -m hw3.overlay_agent "When does the Redwater lost-property chest open, and where is the sample claim ticket?" --campaign A --as-of 2026-11-30 --model qwen3:4b
```

За потреби HW2 setup, лише штатними командами з кореня:
`uv sync --project hw2 --locked` та
`uv run --project hw2 --locked python -m evals.hw2.ci prepare`.
Цей крок setup не запускав і HW2 index не змінював.

Контракти: [v4 descriptions](../../prompts/hw3/tools/v4/DESCRIPTIONS.md),
[planner prompt](../../prompts/hw3/overlay_agent_v1.txt).


## Фактичний результат 2026-12-06

**111 tests passed, 0 failures/errors**, включно з 18 overlay tests.
[Фінальний evidence](evidence/overlay_rag_20261206_final.json) містить відповіді,
перевірені citations і traces для A: 2026-11-24, 2026-11-30, 2026-12-01,
2026-12-06; B: 2026-12-06; synthetic equal-precedence conflict fixture.
Перший verification artifact також збережено.

У цьому flow — 0 writes/proposals/tags; підтриманий clue green bowl лишається
у відповіді. Окремо перевірено відмову від tool call save_session_note, неповних
siblings, invented IDs/quotes/locators і повторного використання evidence іншого run.
Bootstrap: 20 inherited files verified. Усі три lock hashes збігаються з попереднім
failure-boundary evidence. Live planner/Ollama capability тут не перевірялася.

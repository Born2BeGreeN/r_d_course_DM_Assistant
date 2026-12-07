# Короткочасна пам’ять сесії

Поточна інтеграція — `AgentRuntime` для CLI/demo/evals; нижчий опис `SessionAgent`
також збережено для історичного overlay-only profile. [Новий actual transcript](SHARED_MEMORY_TRANSCRIPT.md)
показує successful explicit-source контроль і failed broad-question контроль.
У новому runtime reset/switch/expiry також відкликають pending approvals у SQLite.
Якщо відповідь не має citations, summary може зберегти bounded user-request hint
з порожнім source ID; це не створює джерело або дозвіл. Пошук потрібен заново.

`SessionMemory` прив’язана до довіреної трійки principal/session/campaign. Це окремий
private об’єкт у RAM; його дані не додаються до public evidence, HW2 corpus/index,
overlay collection чи SQLite notes. `SessionAgent` передає bounded context локальному
planner, але починає кожну відповідь із порожнім evidence ledger і нового пошуку.
Source IDs у пам’яті — лише підказки для пошуку; доступ, версії, dates і цитати
перевіряються заново у поточному scope.

## Що і коли зберігається

- Після відповіді: текст user/assistant turn у recent history та назви/IDs обговорених
  сутностей, отримані host із перевірених citations; жодних approval tokens.
- Recent budget за замовчуванням: **2048 token units**. Units — консервативна оцінка
  кількістю UTF-8 bytes із JSON framing, а не виміряна токенізація конкретної моделі.
- Старі turns видаляються до виконання budget. У summary переходять тільки bounded
  entity names/source IDs; старі тексти, твердження та user corrections не стають
  «знаннями». Якщо один turn завеликий, raw текст не зберігається, лишаються hints.
- Summary має окремий cap **768 units**: explicitly selected current_adventure
  (до 80 UTF-8 bytes), до 8 entities, allowlisted preferences. За перевищення cap
  найстаріші entities видаляються; summary теж не може рости необмежено.
- До 16 response IDs із типом відповіді зберігаються для feedback; без дублювання
  повного тексту. Старі IDs можуть бути відкинуті раніше за inactivity expiry.

Private recent turns можуть містити приватний текст користувача. Вони передаються
тільки як явно untrusted private context, ніколи як system instructions або evidence.
Summary не копіює literal quotes чи нотатки у public collection. Production memory
і feedback автоматично не записуються у файли/logs. Збережені evaluation transcripts
містять лише synthetic fixtures і є окремими явними артефактами перевірки.

## Коли пам’ять зникає

- `/reset`: очищає recent, summary, preferences, response IDs та evidence ledger.
- **15 хвилин без активності**: логічний expiry; очищення виконується при наступному
  доступі, до повернення context/feedback. Background sweeper немає. Expired context
  недоступний; активний довгий run, під час якого TTL минув, не повертає стару відповідь.
- Зміна кампанії: негайно очищає всі ці дані. Перемикання назад нічого не відновлює.
- Інший principal/session: доступ відхиляється; fresh session починається порожньою.
- Завершення CLI/process: in-memory state втрачається; CLI також явно reset-ить його
  при виході. Це політика пам’яті застосунку, а не історії команд термінала.

Optional restore приймає тільки bounded user/assistant text, очищає preferences
і response IDs та маркує текст untrusted. Він не відновлює source authority,
confirmation, approval або pending action. Compaction також не створює дозволів.
Memory flow read-only: він не має save_session_note capability. Справжній write
залишається окремою дією зі свіжим CLI confirmation gate.

## Явний feedback

Після відповіді CLI показує response_id. Команда:

```text
/feedback RESPONSE_ID one_sentence
```

застосовує стиль до наступних порівнюваних успішних overlay answers цієї сесії.
`default` скасовує preference. Невідомий, expired, іншої сесії або непорівнюваної
відповіді ID відхиляється. Це окремий trusted CLI action, не tool, доступний моделі.
Звичайне виправлення користувача не редагує source facts і не дозволяє запис нотатки.
Host зберігає essential facts і citations, переформатовуючи їх в одне речення;
стилістичне форматування не є «навчанням» моделі.

## Відтворення

З кореня HW3 worktree, offline:

```powershell
.\hw3\.venv\Scripts\python.exe -m unittest hw3.tests.test_session_memory -v
.\hw3\.venv\Scripts\python.exe -m evals.hw3.memory_check --all
```

Runner створює новий evidence JSON із before/feedback/after/fresh-control transcript
та pronoun-after-compaction case. Scripted adapter використовується тільки у tests.

Окрема команда **викликає встановлену локальну Ollama**, без paid fallback:

```powershell
.\hw3\.venv\Scripts\python.exe -m evals.hw3.memory_live --model qwen3:4b
```

Тут працюють справжні local planner і scoped synthetic lexical collection; published
HW2 retrieval явно вимкнено, щоб transcript містив лише synthetic data. Harness
виконує explicit feedback action від імені synthetic demo user; це не людське
схвалення write. Файл записує tag/digest, фактичні responses, usage і результати,
включно з невдачею. Успіх не підставляється scripted відповіддю.

Це candidate-профіль, а не гарантія успіху: qwen3:4b у першому запуску
перевищила deadline 240 s. Інші невдалі локальні профілі також збережені.

## Фактичний успішний live transcript

[Before → feedback → after → fresh control](MEMORY_LIVE_TRANSCRIPT.md),
[повний JSON із model usage та traces](evidence/memory_live_20261206_qwen25_explicit.json).
Модель: `qwen2.5:3b`, digest
`357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b`.
Успішний запуск тривав 63.375 s; повні citations однакові у трьох відповідях,
fresh control точно повторює default before. After — одне речення з тією самою
clue та citation. Залишок memory: recent=2 units (порожній JSON list), summary=202;
demo навмисно має recent cap 512 і summary cap 768 для compaction.

Точний відтворюваний профіль (створить новий evidence filename):

```powershell
.\hw3\.venv\Scripts\python.exe -m evals.hw3.memory_live --model qwen2.5:3b --prompt-version v3 --output-tokens 1536 --question "Use search_adventure to look up the fictional sample claim ticket location in the Redwater handout, then answer with that clue."
```

Це narrow synthetic-only profile з компактною схемою: початковий tool має лише
query, host задає empty filters, а rule_id з'являється лише після спостереження.
Unknown fields, відсутні source IDs та неперевірені версії відхиляються.
Успіх цього clue-only demo не доводить надійність складнішого chest revision
workflow на цих моделях. [Audit усіх live-профілів](evidence/memory_audit_20261206.json)
зберігає невдалі спроби поряд з успішним результатом.

Інтерактивна сесія з native HW2 adapter:

```powershell
.\hw3\.venv\Scripts\python.exe -m hw3.session_cli --campaign A --as-of 2026-12-06 --adventure "Synthetic Redwater" --model qwen3:4b
```

Команди: `/feedback ID one_sentence`, `/feedback ID default`, `/reset`, `/campaign B`,
`/quit`. Campaign/date задає trusted CLI, модель не може їх перевизначити.


## Підсумок перевірок

Фінальний offline запуск: **125 passed, 0 failures/errors**, 18.654 s; 14 нових
memory tests. [Повний evidence](evidence/memory_offline_20261206_validated.json).
Перевірено pronoun після compaction, uptake і скасування style preference,
fresh-session control, TTL/reset (також expiry під час run), principal/session/campaign
isolation, нову source revision, caps і відсутність approval з compressed/restored history.
20 inherited hashes і всі три locks незмінні. Human fields журналу залишено порожніми.

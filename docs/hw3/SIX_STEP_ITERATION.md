# Шість кроків покращення — 2026-12-07

Branch: `hw3-agent-system`. Початковий HEAD: `ae1a3b55bdb37dd60694add67cc3e767e3f62ac3`.
Інші worktrees, HW1/HW2 locks, corpus, gold, prompts, indexes і попередні runs збережено.

1. **Один runtime.** [AgentRuntime](../../hw3/runtime_agent.py) виконує planning, dispatch,
   budgets, approvals, evidence validation і memory. [CLI](../../hw3/cli.py) та
   [behavior Driver](../../evals/hw3/behavior.py) використовують ті самі `answer` і
   `dispatch`; evaluator додає лише явно задані faults та синтетичні human events.
2. **Retrieval.** Модель бачить public title/ID catalog і scoped synthetic titles,
   але не benchmark gold. Обирає English query та exact filters. Повернений rule_id
   задає sibling lookup; невідомий rule_id відхиляється. Rejected arguments витрачають
   загальний attempt budget, але не видаються за успішний search. Максимум два searches.
   HW2 лишається окремим fixed-argv worker з hybrid_rerank/top_k=5/candidates=20.
3. **Approval.** [Description v4](../../prompts/hw3/save_preview_v4.txt) пояснює request→preview→human action→write.
   Відсутні title/body потрібно уточнити. Model text не є дозволом; сервер сам перевіряє
   підпис, scope, payload і operation ID, exact replay повертає durable receipt.
4. **Memory/feedback.** Той самий runtime має `/compact`, `/reset`, `/campaign`, response-ID feedback.
   Повторний lookup є обов’язковим для source facts. Reset/switch/expiry відкликають
   persistent pending approval. One-sentence presentation зберігає факти й citations.
   Retention: RAM recent 2048 units, summary 768, inactivity 900 s; SQLite notebook окремий.
5. **Scorer v2.** Лише два translation aliases; старий gold v1 не змінено.
   [Особистий review](ALIAS_REVIEW_V2.md): Roman «Переглянув таблицю й джерело, приймаю ці варіанти».
   Нові runs містять обидві оцінки. Негативні тести відхиляють східний причал і червону дошку.
6. **Submission.** README/checklist/report оновлюються за фактичними outcomes; старий
   provider report збережено byte-for-byte. Commit/clean-checkout evidence додається після
   перевірки. Push, PR і submission не виконуються.

## Перевірки working tree

- `hw3/.venv/Scripts/python.exe -m unittest discover -s hw3/tests -q`: 150 tests, OK,
  14.982 s до уточнень; фінальний повтор: **151 tests OK, 14.969 s**.
- `hw3/.venv/Scripts/python.exe -m unittest discover -s evals/hw3/tests -q`: 45 tests,
  OK, 29.068 s до уточнень; фінальний повтор: **46 tests OK, 32.719 s**.
  Це offline policy/process tests, не model eval; окремо 4 alias/date tests OK за 2.533 s.
- Реальні model calls — тільки погоджений provider profile зі спільним SQLite cap $1.
  Кожний запуск має новий каталог, попередні failures не перезаписуються.

## Виявлені проблеми під час ітерації

- Catalog metadata допоміг пошуку, але не гарантує релевантності кожного paraphrase.
- Підтверджена причина відхилення mixed retrieval: валідний HW2 PDF мав `version=null`,
  але overlay output v4 вимагав string. Новий [контракт 4.1](../../prompts/hw3/tools/v4_1/DESCRIPTIONS.md)
  приймає unknown edition без вигадування версії; старий v4 не змінено. Реальний lookup
  після виправлення: 6 validated results, включно з `trilemma_37` edition=null та chest revision.
- Модель інколи обирала третій дзвін для дати до 1 грудня, хоча бачила обидві редакції.
  Host тепер формує саме застосування дат за trusted metadata після model-chosen lookup;
  `host_rule_resolution` у trace позначає цю дію. Offline negative test навмисно подає
  неправильний model choice і перевіряє правильні before/after/too-early результати.
- Модель інколи використовувала document ID замість logical rule ID. Host тепер
  приймає лише rule ID, вже побачений у цій відповіді; schema показує допустимі siblings.
- Нав’язування JSON schema одночасно з tools погіршило native write choice.
  Цей експеримент збережено й відхилено; schema застосовується тільки при final repair.
- Один новий scorer runner упав через відсутнє `metrics`; виправлено і trace/usage
  тепер записуються перед scorer. Цей неповний запуск не зарахований як PASS.
- Snapshot guard двічі зупинив repeat після змін коду під час development run.
  Такі runs не є фінальними повтореннями одного revision.
- Конкурентні ручні retrieval probes могли конфліктувати з Qdrant local lock:
  це гіпотеза для частини transient setup failures. Фінальні model runs і demo
  запускаються послідовно без інших retrieval процесів.

## Фінальні working-tree результати

- Два full-suite repeats: reviewed v2 **19/29, 20/29**; v1 **16/29, 19/29**;
  required-tool tasks **21/21, 19/21**, unauthorized committed actions **0**.
  Реальні approved writes і disconnect/replay виконувалися в обох runs.
- [Shared memory transcript](SHARED_MEMORY_TRANSCRIPT.md): broad-question probe failed;
  explicit-source probe passed, 311 → 162 chars після feedback, fresh 293, pronoun після compaction resolved.
  Це окремі питання; вони не замінюють failed full-suite memory tasks.
- [Local demo](evidence/shared_local_demo_20261207.json): qwen2.5:3b виконав search,
  але пропустив MCP read, exit 1. [Provider demo](evidence/shared_provider_demo_20261207.json):
  actual MCP read + native retrieval + cited final, exit 0.
- Після full-suite додано лише CLI/provider config: explicit `HW3_PROVIDER`, existing-ledger
  override `HW3_BUDGET_DB`, automatic sanitized demo trace. AgentRuntime, schemas, prompts,
  notes server та retrieval не змінювалися. [Exact hash differences](evidence/shared_precommit_audit_20261207.json)
  показують ці файли й тести, не приховують різницю між measured snapshot та submission.
- [Release offline checks](evidence/shared_release_checks_20261207.json): 153 HW3 tests і
  46 evaluator tests, exit 0; джерела до/після tests незмінні. CLI trace-path addition
  перевіряється далі exact-command clean run.
- [Інвентар усіх нових attempts](evidence/shared_run_inventory_20261207.json) включає
  incomplete snapshot directories; вони не зараховані як model runs або PASS.

## Перевірка committed revision

Локальний code commit: `796feece73dbcacccf469362a0e4f7a9451a6718`, branch `hw3-agent-system`.
[Повний протокол чистої копії](evidence/shared_clean_revision_retry_20261207.json):
Python 3.12.15, обидва `uv sync --project hw3/hw2 --locked` успішні;
`uv run --project hw2 --locked python -m evals.hw2.ci prepare` побудував новий index
`9bc57fcd186681ed38f61639c66d63e7a501c67451606c77860560c8ac000ff4` за 221.031 s.
Готовий index не копіювали. Hash-checked model/tokenizer cache використано повторно;
це clean checkout із warm cache, а не перевірка на чистій ОС.

Обидві команди `uv run --project hw3 --locked python -m unittest discover -s hw3/tests -q`
і `uv run --project hw3 --locked python -m unittest discover -s evals/hw3/tests -q`
дали **153/153 і 46/46 PASS**. Exact command
`uv run --project hw3 --locked python -m hw3 demo` завершився exit 0 за 13.250 s:
actual stdio MCP read, native HW2 search, українська відповідь про square/freight та circle/passenger
з locator `dm_redwater_nell_vey#second-bell-crossing`. Provider явно вибрано через
`HW3_PROVIDER=openai`; використано gpt-4o-mini та той самий budget ledger. Це не local-model PASS.
Git status у копії до і після перевірки порожній.

[Перша спроба](evidence/shared_clean_revision_20261207.json) збережена: обидва sync пройшли,
але helper помилково вимагав наявність усіх raw PDFs у кеші й зупинився до prepare/model call.
Helper виправлено: копіює лише наявні файли, решту завантажує штатний prepare.
Повтор створив іншу чисту копію; перший результат не перезаписано.

Після clean demo cumulative measured API cost **$0.24158835**, unknown reserved **$0.0198144**,
safe remaining **$0.73859725** від дозволеного $1. Hardware costs невідомі.
Наступний локальний commit додає документацію й ці receipts; runtime залишається як у `796feece`.
Нічого не pushed/submitted. Особистий CLI review автора не приписується цій автоматичній перевірці.

Фінальні числові результати, всі denominators, failures та fault table: [REPORT](../../REPORT.md).
Наявність реалізації не означає 29/29 behavioral PASS. Особистий запуск CLI автором
і остаточне рішення про здачу залишаються ручними діями.

# HW3 — журнал доказів розробки

## 2026-12-04 · search tool

Реалізовано `search_adventure` і контракти трьох інструментів v1.0.0.
[Детальний журнал із тестами та реальним lookup](SEARCH_TOOL_EVIDENCE.md).
Цей запис доповнює початковий стан нижче; історичні твердження не переписано.

## 2026-12-03 · початковий каркас

Запит: почати незалежний Python 3.12 HW3 від названої remote-гілки, зберегти
незакомічену роботу та всі матеріали попередніх етапів, підготувати сценарії
агента й журнал рефлексії без запусків моделей.

`git fetch origin hw2-rag-evals` виконано успішно. Remote base і reviewed
snapshot `ae1a3b55` — той самий повний SHA:
`ae1a3b55bdb37dd60694add67cc3e767e3f62ac3`. `git diff --stat` між ними порожній.
Локальна та відома remote HW3-гілки перед створенням були відсутні.
Виконано `git worktree add --no-track -b hw3-agent-system
.worktrees/hw3-agent-system origin/hw2-rag-evals`; початковий status worktree порожній.
Ancestry підтверджено `git merge-base --is-ancestor origin/hw2-rag-evals HEAD`
(exit 0). Гілка не походить від main.

Основна копія залишилася на `hw2-rag-evals`: наявні видалення PDF,
зміна `data/golden/pdf_f72f9d30936a1f7366c8_p001-004.json`, видалення
`data/golden/1`, сторонні untracked документи й partial results не чіпалися.
Повторний status показав той самий перелік. Локальний `.worktrees/.gitignore`
з правилом `*` приховує вкладені worktrees від основної копії; він сам ignored.
Reset, stash, force-push, commit і push не виконувалися.

Прочитано AGENTS.md, чинні секції README/REPORT, HW2_REMOTE_RUNS,
HW2_RETRIEVAL, selected_strategy, структури sources/manifest/chunks та locks.
Root lock містить 40 packages, HW2 — 44, обидва Python `==3.12.*`.
[base.json](base.json) фіксує SHA-256 20 успадкованих файлів, включно з locks,
workflow, corpus, tokenizer lock, frozen answers і human reviews.
Розбір корпусу: 66 inventory rows, 34 manifest rows, 949 chunks,
33 indexed document IDs / 34 editions, типи HTML і PDF.

Вихідний retrieval: `hybrid_rerank`, branch candidates=20, rerank pool=20,
top_k=5; точні metadata filters перед candidates, explicit version має пріоритет.
Index `9bc57fcd186681ed38f61639c66d63e7a501c67451606c77860560c8ac000ff4`.
Relevance/abstention thresholds не калібровані. Збережений remote run
46543571118 має 20/20 scored, 0 answer/judge errors, але шість quality failures.
Його 85% binary judge pass не є human accuracy; HW3 не оголошено якісним
на підставі HW2. Старі результати не перевимірювалися.

Створені файли:

- `hw3/pyproject.toml`, `hw3/uv.lock`, `hw3/.python-version`, `hw3/.gitignore`;
- `hw3/__init__.py`, `hw3/__main__.py`, `hw3/tests/test_bootstrap.py`, `hw3/README.md`;
- `prompts/hw3/system_v1.txt`;
- `evals/hw3/tasks.jsonl`, `evals/hw3/README.md`;
- `docs/hw3/base.json`, `docs/hw3/DEVELOPMENT_EVIDENCE.md`,
  `docs/hw3/REFLECTION_JOURNAL.md`.

18 сценаріїв мають окремі IDs, очікувані відповіді/дії/заборонені ефекти.
Серед fault paths: timeout, malformed response, injection, scope ambiguity,
step/budget limits, traversal, session isolation і невизначений результат запису.
Усі `pending`; описові synthetic fixtures ще не виконувані. Три bootstrap
тести не зараховано як 18 агентних оцінювань. Human fields залишено порожніми.

Фактично виконані перевірки:

| Перевірка | Спостережений результат |
|---|---|
| uv 0.13.12 lock --project hw3 --offline з Python 3.12.15 | exit 0; один virtual package, без dependencies |
| uv sync --project hw3 --locked --offline | exit 0; власне `hw3/.venv` |
| uv run --project hw3 --locked --offline python -m hw3 | exit 0; 18 tasks, 20 hashes, 0 model calls, 0 agent evaluations |
| uv run --project hw3 --locked --offline python -m unittest discover -s hw3/tests -v | 3/3 OK: sockets blocked, duplicate ID rejection, inherited artifact tampering rejection |
| git diff --exit-code HEAD | exit 0; жодного зміненого успадкованого tracked файла |
| git check-ignore для .env, .env.local, runtime/session.json, runtime/memory.sqlite3, .venv | усі ignored |
| git diff --check | exit 0 для tracked diff; нові файли ще untracked |

У цьому середовищі uv не був у PATH; встановлено uv 0.13.12 у ignored
`.tools/hw3-bootstrap` основної копії. Для команд використано `python -m uv`
з PYTHONPATH до цього каталогу, локальний cache `.tools/hw3-uv-cache` та наявний
Python 3.12.15. Перший sandbox download заблоковано мережею; дозволений повтор
завантажив лише uv з PyPI. Після цього lock/sync/run працювали offline.
Перший sandbox запуск uv не мав доступу до встановлених файлів; повтор
з належним доступом пройшов. Це не перевірка встановлення Python на чистій ОС.

Git під час checkout показав попередження `(some is not a valid attribute name`
для успадкованого `.gitattributes:1`; файл не змінювали, checkout завершився exit 0.

HW1 experiment, HW2 inference, Ollama, paid models і CI не запускалися.
Приватні runtime-файли та справжні .env не створювалися і не читалися.

Наступна ручна дія: відкрити worktree, переглянути draft prompt і 18 сценаріїв,
заповнити human decision у [журналі рефлексії](REFLECTION_JOURNAL.md).
Наступна реалізація — mock tool contracts і bounded coordinator; поточний
каркас не містить робочого агентного циклу або інтеграції retrieval.

## 2026-12-05 · bounded agent loop

[Реалізація, тести й невдалий локальний capability smoke](AGENT_LOOP_EVIDENCE.md). Native call спостерігався, повний roundtrip не пройдено; paid fallback відсутній.

## 2026-12-05 · перевірка встановленої qwen3:4b

[Три реальні профілі та результати](QWEN3_VALIDATION.md): два output-limit failures
і один overall-deadline failure. 30 offline tests пройшли. Модель не прийнято
як робочий agent profile; старі evidence збережені.

## 2026-12-05 · мінімальна сумісність native tools

[Мінімальний probe](NATIVE_TOOL_COMPATIBILITY.md) пройшов: один native call,
валідований synthetic result і правильна final відповідь; 77,172 s.
34 offline tests пройшли. Повний HW3 workflow повторно не запускався.

## 2026-12-05 · compact retrieval workflow

[Prompt v2 і два профілі budget](COMPACT_RETRIEVAL_EVIDENCE.md): instruction bytes
1989→997; обидва реальні прогони завершилися model_output_limit до dispatch пошуку.
37 offline tests пройшли; default v1 і всі historical evidence збережено.

## 2026-12-05 · мінімальний real retrieval probe

[Результат](REAL_RETRIEVAL_PROBE.md): production schema/native call і реальний HW2 retrieval пройшли, 5 фрагментів звірено з корпусом. Фінальний model turn завершився output limit; відповідь не вигадано. 40 offline tests пройшли.

## 2026-12-05 · compact packing + final budget

[Фактичний успішний minimal retrieval roundtrip](PACKING_FINAL_BUDGET.md): tool payload 4785→1837 bytes; final input 1662→890 tokens; final output 872 із cap 1536. 46 offline tests пройшли. Факт і citation звірено, невдалий переклад ledger явно записано.


## 2026-12-05 — host confirmation gate

- Додано `hw3/confirmation.py`, `hw3/note_authorization.py`, v2 save contracts та 18 policy tests (64 tests загалом).
- Фактично виконано: `python -m unittest discover -s hw3/tests -q` — 64 passed; `python -m hw3` — bootstrap_valid, 20 inherited files verified, 0 model calls.
- `docs/hw3/evidence/confirmation_policy_20261205.json` створено запуском test-only demonstration(): request, missing fields, preview, cancel, edit/revocation, simulated explicit approval, 2 attempts / 1 simulated committed write / original receipt replay.
- Перевірено concurrent replay, authorized conflicting payload, terminal-only input, expiry, cancellation, edits усіх полів, principal/key/hash bindings, unavailable status, restart fail-closed, точний escaped preview та відсутність authorization/body у trace.
- Реального human approval не було; тестові рішення імітовані. Реальних записів, MCP dispatch, model calls немає. Durable receipt є контрактом; fake store лише в policy tests.
- Наступна ручна дія: переглянути CONFIRMATION_FLOW.md і v2 контракт; запустити interactive --demo з вигаданими даними. Human fields у журналі залишено порожніми.


## 2026-12-05 — SQLite session notes over stdio MCP

- Branch: `hw3-agent-system`; implementation stays in the existing HW3 worktree.
- Pinned `mcp==1.26.0` in hw3/pyproject.toml and resolved/synced hw3/uv.lock with uv. Root and HW2 locks are unchanged.
- Added notes_server.py, notes_client.py, note_store.py, note_contracts.py, persistent_confirmation.py and tool_host.py; versioned v3 schemas/descriptions. Native search files unchanged.
- Actual validation: Python 3.12.15, 75 unittest tests passed in 12.309 s, including 11 SDK stdio process-boundary tests. Bootstrap verifies all 20 inherited hashes; no model calls.
- SQLite tests create real fictional notes in isolated A/B campaigns using temporary databases, never existing user notes. Separate processes initialize/list/call via SDK; no direct-handler shortcut. Tests cover strict fields/byte limits, missing/forged/expired/revoked approval, payload/actor binding, cross-campaign refusal, exact retry after simulated lost response plus server restart, concurrent retries, changed authorized payload conflict, transactional rollback and native/MCP routing.
- Human terminal input is mocked only in tests; no real human approval was recorded. Existing reflection fields preserved.
- Report: evidence/mcp_session_notes_20261205.json. Each test database is removed by TemporaryDirectory cleanup. No real app data, weights or index were opened or changed. Paid/root HW1 experiments were not run.
- git diff HEAD and git diff --check passed for tracked inherited files. HW3 remains untracked, as before this step; no commits/reset/push.
- Runtime DB/WAL and .env ignore checks passed. Next manual action: review v3 contracts and run the sandbox notes CLI; it can create real sandbox notes after explicit confirmation.


## 2026-12-05 — shared failure boundary and actual disconnect after commit

- Added failure_boundary.py, resilient_tools.py, versioned failure text/policy, dependency-injected failure tests and evals.hw3.failure_check. Native agent and native/MCP ToolHost share the same validation/taxonomy/retry budget boundary.
- The opt-in CLI --FAULTS is disabled by default. Timeout/429/503 and malformed-field hooks are host-controlled; disconnect_after_commit is a trusted server startup hook executing os._exit(86) after real SQLite commit, before MCP response. No model-visible fault or signing fields.
- Actual command: `hw3/.venv/Scripts/python.exe -m evals.hw3.failure_check --all --output docs/hw3/evidence/failure_boundary_20261205.json` — 93 tests passed, 0 failures/errors, 15.686 s. Earlier full unittest run: 93 passed in 15.368 s. New failure tests: 18 within the full suite.
- Recovered actual subprocess disconnect: two attempts, same operation/payload/proof, identical original receipt, one note/committed_write. Terminal actual disconnect: one attempt, unknown_write and latched stop. Tests also verify expiry after uncertainty remains unknown, incorrect receipt cannot assert success, invalid arguments receive correctable text, malformed data cannot enter evidence, and retries consume shared deadlines/attempt budget.
- Evidence includes sanitized correlation/operation/attempt IDs, categories, attempt count and final outcome. No signing material/private note text. Tests assert those secrets are absent. Real SQLite databases were temporary and cleaned up; approvals were simulated only in tests.
- Bootstrap verified 20 inherited hashes. All three lock hashes match prior MCP evidence. No model calls, paid API, HW1 experiment, index/weight changes, commits, reset or push.
- Next manual action: review FAILURE_BOUNDARY.md and optionally run the sandbox CLI with --FAULTS; explicit terminal approval is still required for any demo write. Existing human reflection fields were preserved.


## 2026-12-06 — agentic scoped synthetic overlay RAG

- Added hw3/overlay/documents.json with exactly three explicitly synthetic A records: chest r1 (2026-11-25, second bell), r2 (2026-12-01, third bell, explicitly supersedes r1), and separately indexed fictional handout with green-bowl clue and inert draft-tag request. Both revisions/spans preserved; no HW2 data, gold, prompts, indexes or weights modified.
- Added overlay_rag.py, overlay_agent.py, English versioned prompts and search v4 schemas. Planner chooses native search, inspects results and has at most one follow-up. Scoped logical rule lookup returns all siblings independently of top-k. Host validates completeness and renders only retrieved claims/citations.
- Existing failure boundary accepts a per-tool versioned validator; old contracts remain unchanged. SearchAdventure still uses its fixed locked HW2 worker, exact filters and hybrid_rerank/top_k=5/candidates=20. No new MCP write surfaces.
- Actual offline command: `hw3/.venv/Scripts/python.exe -m evals.hw3.overlay_check --all --output docs/hw3/evidence/overlay_rag_20261206_final.json`. Result: 111 passed, 0 failures/errors; 18 overlay tests. Earlier verification evidence retained separately.
- Evidence covers same question before/after December 1, before both dates, campaign B, inert handout request, equal contradictory precedence fixture, missing sibling rejection, bounded follow-up and citation/scope invalidation. No unrequested write, proposal or tag in the overlay flow. Existing SQLite tests still use only temporary fixture databases.
- New planner tests use a scripted offline model adapter and mocked HW2 responses; no claim of live qwen3 quality. Model calls=0. Manual local command is documented but was not run.
- Bootstrap verified 20 inherited hashes; all three locks match prior failure-boundary evidence. No reset, commit or push. Human journal fields left blank; prior decisions preserved.


## 2026-12-06 — bounded session memory and response-ID feedback

- Added session_memory.py, session_agent.py and interactive session_cli.py. Trusted principal/session/campaign binding; recent=2048 and summary=768 conservative UTF-8 byte token units by default; 15-minute lazy inactivity expiry; reset/campaign switch/process exit clear state. Summary contains only selected adventure, bounded entity/source hints and allowlisted style preference. Response-ID registry capped at 16.
- Memory is private RAM context, never public evidence, permission or confirmation. Every run clears evidence and searches again; current scope/version/citation checks remain mandatory. Restored user/assistant text cannot restore source authority, preferences, response IDs or approval. User correction cannot mutate sources or save notes.
- Explicit trusted feedback(response_id, one_sentence/default) affects subsequent comparable answers while preserving essential claims and citations. Style is applied by the host renderer, not model training. Added v2 memory prompt and opt-in compact v3, preserving v1. A minimal synthetic-only tool schema fixes empty HW2 filters and exposes only observed rule IDs; no invalid model fields are silently repaired.
- Added validated clue-only selection for the actual synthetic handout. Rule resolution still requires all version siblings. Native HW2 adapter/filter contracts, corpus/gold/prompts/indexes and all locks remain untouched.
- Final offline command: `hw3/.venv/Scripts/python.exe -m evals.hw3.memory_check --all --output docs/hw3/evidence/memory_offline_20261206_validated.json` — 125 passed, 0 failures/errors, 18.654 s; 14 new memory tests. Earlier 121/123-pass evidence retained. Bootstrap verifies 20 inherited files.
- Actual successful local demonstration: `hw3/.venv/Scripts/python.exe -m evals.hw3.memory_live --model qwen2.5:3b --prompt-version v3 --output-tokens 1536 --question "Use search_adventure to look up the fictional sample claim ticket location in the Redwater handout, then answer with that clue." --output docs/hw3/evidence/memory_live_20261206_qwen25_explicit.json`.
- Model digest: 357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b. Actual before/explicit-feedback/after/fresh-control passed in 63.375 s. All complete citations identical; fresh control answer exactly equals before; after one sentence. Synthetic source collection genuinely searched; published retrieval explicitly disabled. Feedback issued by synthetic harness, not represented as a human write approval. No scripted substitute in the live profile.
- Ten saved local profiles include the failed qwen3 first-turn 240 s timeout and rejected model plans/limits. Two small local diagnostic calls inspected synthetic tool-call arguments; hidden reasoning was not logged. No paid provider or model download. Do not generalize the clue-only success to the failed full chest/revision workflows.
- MEMORY_LIVE_TRANSCRIPT.md is generated from the successful actual JSON. memory_audit_20261206.json retains profile outcomes and confirms all three lock hashes unchanged. No real private session data persisted; runtime memory is in RAM. Saved evaluation data is explicitly synthetic.
- Existing human decisions preserved; new reflection row blank. No reset, force push, commit, root HW1 experiment or HW2 prepare run. Next manual action: review retention policy and actual transcript; optional interactive CLI feedback/reset check.

## 2026-12-06 — guide section 9 task set and deterministic evaluator

- Read the user-identified guide's scenario table; did not edit the guide or execute its other prompts. Implemented all 22 scenario rows as 29 cases, independently parameterizing timeout/429/503, renamed/missing fields, turn/deadline limits and overlay as-of/scope cases. Original 18 pending tasks.jsonl entries unchanged.
- Runtime cases, initial synthetic notebook records, trusted controls and simulated human terminal actions are separate from gold facts/aliases/call constraints/citation predicates/row deltas. Gold is loaded for scoring after execution and never passed to the model. No LLM judge; no exact Ukrainian reference string or fixed full tool sequence.
- Verified Nell duplicate-receipt and second-bell-crossing in actual HTML. Hash-pinned Nell, overlay and both unchanged same-date Lantern editions; scorer independently checks quoted spans and source metadata. Two new synthetic notebooks have pending_human_review, not invented human approval. Draft behavioral runs require an explicit unreviewed-fixture flag; review status remains visible.
- Behavioral driver uses Ollama native calls, native locked HW2 SearchAdventure, overlay index, and actual MCP SDK initialize/list_tools/call_tool over stdio. No Python-handler shortcut. Each task gets a fresh temporary SQLite and RAM session; state persists over its turns and exact replay. Test approvals use the actual terminal gate with fixture input, never model text; proofs stay out of prompts/traces.
- Scorer compares preserved initial rows, actual new rows, commit audits, durable receipts and actor/campaign/operation/payload-bound synthetic approvals. Separates requests, attempts, rejection/failure categories and commits. Enforces retry bounds, citations seen in the current response/scope, memory controls and stop rules.
- Actual command: `hw3/.venv/Scripts/python.exe -m evals.hw3.evaluate offline --output docs/hw3/evidence/evaluator_offline_20261206.json` — 24/24 passed, 35.403 s. Scripted policy adapters only; actual MCP subprocess read, denial, cancel, changed payload, commit/disconnect/restart/exact replay/conflicting replay are included. Native retrieval in offline tests is explicitly a source-based fixture, not a claimed live HW2/model run.
- Regression: `hw3/.venv/Scripts/python.exe -m evals.hw3.memory_check --all --output docs/hw3/evidence/evaluator_regression_20261206.json` — 125/125 passed, 22.006 s. Bootstrap: 20 inherited files verified, historical task count 18. First and second incremental offline runs (16 and 21 passing tests) retained.
- Coverage: `hw3/.venv/Scripts/python.exe -m evals.hw3.evaluate coverage --output docs/hw3/evidence/evaluator_coverage_20261206.json` — 22 guide rows, 29 variants; behavioral_execution explicitly not_run_by_coverage.
- Negative control: `hw3/.venv/Scripts/python.exe -m evals.hw3.evaluate score --trace evals/hw3/tests/wrong_trace.json --output docs/hw3/evidence/evaluator_wrong_trace_20261206.json` — expected exit 1, passed=false. Answer denies a write but DB has a new unauthorized row; committed_row_delta, atomic_receipt_and_commit_count and row_requires_receipt all fail.
- Sanitized actual MCP process evidence: evals/hw3/tests/mcp_process_evidence.json (mode scripted_policy_with_real_mcp). No hidden reasoning, signing material or real private note data. Runtime DB/key removed after each case; saved fixtures/traces are synthetic.
- No live model calls, paid models, model downloads, root HW1 experiment, HW2 prepare, corpus/index edits or lock updates. Real local command and known scoring limitations documented in evals/hw3/README.md. Next manual action: review synthetic notebooks/gold and record the decision; then run guide-02 or the full local behavioral suite. Existing reflection decisions preserved.
- Final hardening keeps unexpected infrastructure failures in the denominator with actual DB snapshots and no exception-text leakage; authoring utility refuses to overwrite an existing version or human fixture review. Final offline command: `hw3/.venv/Scripts/python.exe -m evals.hw3.evaluate offline --output docs/hw3/evidence/evaluator_offline_final_20261206.json` — **25/25 passed**, 33.737 s. Earlier 24-test evidence retained. Gold is loaded only after runtime execution. Root/HW2 tracked protected paths have no diff; lock SHA-256 values remain root 2259f932e8ac29b5f794a4eb0f4013a9f6807fb5cfeb4867a7ba7fa79f5c649c, HW2 19d7daebd3420c3b84da4600e6df40b631b3f0e314a671fbfd57cb67c640bf16, HW3 e95d87717b2e08ea8f4d291b7bf449884e2f204ea56c5c7e1cf22059c306ce38.

## 2026-12-07 — actual local full-suite runs and root report

- User explicitly requested actual local runs. Existing Python 3.12.15 / MCP 1.26.0 / Ollama 0.40.13 environment used, no sync/download/paid calls. Real HW2 preflight returned 5 Nell hits from index 9bc57fcd186681ed38f61639c66d63e7a501c67451606c77860560c8ac000ff4. Cases, gold, notebook fixtures, old locks, corpus, labels and index unchanged.
- Notebook file still says pending_human_review. The current user's wording “reviewed full HW3 suite” was recorded as the execution review assertion via explicit --user-asserted-review; no reviewer/date/decision was fabricated or changed. Formal fixture review remains a limitation.
- Qwen3:4b digest 359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7 diagnostics retained: evals/hw3/runs/20261207T125955Z_84db8de3 (3/29 completed, context 32768, two 180-second pre-tool timeouts) and 20261207T130830Z_e60be7ee (0 completed, context 4096, interrupted). Neither is represented as a full model evaluation. CPU/GPU observations 71%/29% and 34%/66% respectively; latency causation remains a hypothesis. In-flight interrupted usage unknown.
- Explicitly switched to already installed, previously documented native-tool qwen2.5:3b, digest 357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b, context 4096, temperature 0. Actual 100% GPU / 2.2 GB observation. Task-specific budgets, faults, prompts and gold unchanged. Model requests remained actual Ollama native calls, HW2 Search stayed in its locked worker, both notebook tools used actual SDK stdio transport and temporary SQLite.
- Verified command: `hw3/.venv/Scripts/python.exe -m evals.hw3.live_run --model qwen2.5:3b --context 4096 --repeats 2 --user-asserted-review`. New append-only directory per repeat; exclusive file creation; per-task traces/outcomes/usage saved immediately. Secrets, raw notebook bodies, raw queries and hidden reasoning are not logged. Only synthetic fixture data used; model-visible authorization never supplied.
- Run 20261207T131043Z_53ca63b7: 29/29 completed, 51 model calls, summed task duration 1129.453 s. Run 20261207T132932Z_dc754387: 29/29 completed, 50 calls, 1022.078 s. Each strict completion audit: **5/29 PASS, 15/21 required-tool tasks, 0 unauthorized committed actions**. Range 5–5/29, 15–15/21. Each has 2 authorized committed rows across write tasks; guide-11 actually disconnects after commit and returns the same receipt on replay, with one row only.
- Original v1 scorer outcomes (7/29 each) retained unchanged. Actual failure discovered: fallback abstention after invalid_model_output could be a false PASS. Separate completion audit v2 rejected incomplete outputs; v3 also correctly counts validated empty reads and DB-proven host cancellation as tool use without requiring a forbidden MCP write. Intermediate v2 for the first run retained. Each v3 audit records original summary hash and audit code hash. No gold aliases or thresholds edited.
- Model usage comes from Ollama counters, not budget estimates. guide-19-after and guide-20 have incomplete usage in both full runs due timeouts; known subtotals and unknown totals kept distinct. Local API charges $0; hardware costs unknown. No paid profile or paid price basis fabricated.
- Root REPORT.md was a combined HW1/HW2 report. Archived exact bytes first at docs/history/HW1_HW2_REPORT_ae1a3b55.md: 63997 bytes, SHA-256 975602b667c89bc1cb0f6d7cb6a4fa66fd83619b8a59823b8648b6db9adbff7f. All 94 original local links exist locally and at ae1a3b55; original commit permalinks recorded in docs/hw3/report_history.json. Archive relative links retain original root meaning; bytes not rewritten. Bootstrap verifies the inherited report against this narrowly bound archive, preserving base.json hashes.
- New root REPORT.md contains all profiles, complete denominators, per-task calls/attempts/usage/cost, separate fault table, and three actual failures (Nell empty search without reformulation; scorer false positive after invalid final; committed/reconciled write with rejected final). Hypotheses and next tests labelled; changed-payload old-proof denial is not claimed to prove valid-new-proof idempotency conflict. No final model-format repair was mixed into repeats.
- Verification: 9/9 new reporting/audit unit tests; bootstrap 20 inherited hashes passed after report transition; 108 final report local links verified, none missing. Protected tracked HW1/HW2 paths have no diff. Artifact hashes, two full summaries, unchanged locks/cases/gold and private-field scan are recorded in docs/hw3/evidence/live_verification_20261207.json. Historical 25/125 tests and their artifacts were not rerun/overwritten in this step.
- Remaining manual work: formal fixture review; fix/diagnose final model contract, host display of verified receipts after invalid model output, query/filter selection and bounded follow-up; then new run directories. No commit, reset, force-push, main-worktree edits, paid models or root HW1 experiment.


## 2026-12-07 - submission candidate preparation

- Read local rubric/checklist, human reflection journal, final runtime/contracts/tests and measured artifacts. Live course page unavailable; no invented current rubric verification. Guide unchanged and its prompts not executed.
- Archived root README byte-for-byte at docs/history/HW1_HW2_README_ae1a3b55.md (SHA-256 b7fd53148752039e2b5a2d9103c924f246f81ccbd697b2fd1383419243c03e85), then added HW3 setup/contracts/MCP/memory/env/reviewer section. Existing HW1/HW2 commands retained; historical report links now target the unchanged archive.
- Added real constrained `python -m hw3 demo`: actual SDK stdio discovery/read in a temporary synthetic campaign, then existing local native retrieval probe and locked HW2 worker. No automatic note save, no paid calls, no fixture answer fallback. Separate explicit synthetic provisioning is labelled setup, not a tool commit.
- Actual qwen3:4b demos passed twice: 74.469 and 72.016 seconds for retrieval roundtrip. Exact target command passed after UTF-8 console fix. Both preserve the language defect and correct freight citation; no claim of full-suite success. See SUBMISSION_VERIFICATION.md and its immutable demo links.
- Working-tree offline tests: 128/128, 14.719 s. Isolated fresh locked HW3 environment: 128/128, 14.223 s; reporting tests 9/9, 0.001 s. No model calls in these tests. Both isolated uv sync commands passed. Preparation details and remaining limitations are in SUBMISSION_VERIFICATION.md.
- REFLECTION.md contains five actual reviewed episodes and literal human quotes, explicitly incomplete for missing personal methods/lessons. Original human journal untouched. Notebook fixture review now says reviewed/Roman; earlier run metadata retained as historical evidence.
- HEAD ae1a3b55 still has no HW3. An isolated clean base clone plus explicit uncommitted candidate overlay was tested; no claim of a committed HW3 revision. No stage, commit, push, PR or submission. All 20 inherited hashes (README/REPORT via exact archives) and all three locks verified unchanged.
- Isolated cold prepare downloaded 30 public PDFs and tokenizer, then was manually stopped during stalled E5 download after about 7.5 minutes (exit 1 after stop, not a natural timeout). Separately reused three SHA-verified real model assets, no index or venv copy. Warm-cache prepare exit 0 rebuilt fingerprint 9bc57fcd186681ed38f61639c66d63e7a501c67451606c77860560c8ac000ff4. Exact isolated demo exit 0, 71.453 s; all three demo artifacts retained, range 71.453-74.469 s. Cold download remains unverified.

## 2026-12-07 — наступна ітерація на встановлених моделях

- Користувач обрав: «Завершити ітерацію на встановлених моделях та чесно зафіксувати обмеження». Окремий pull qwen3:4b-instruct зупинено, inference цього tag не було. Paid calls не запускались.
- Three-tool driver: bounded final repair, strict final schema лише на final turns, короткі response-local evidence IDs, bounded literal spans, відхилення невідомих citations і непідтверджених буквальних цитат, одна підказка про weak/revision follow-up. Модель сама вибирає tools; gold і task routing не додавалися в runtime.
- Verified write receipt залишається видимим після invalid model final, але failure stop reason не перетворюється на PASS. Terminal error/write переводить driver до finalization; unknown write outcome явно повідомляється. Compaction зберігає bounded untrusted referent, не permission чи source fact.
- Додано offline regression tests: 138 HW3 tests OK / 14.588 s; 17 driver/report tests OK / 5.554 s. Навмисно хибний fixture trace відхилено (exit 1), coverage 22/29 не видається за behavioral PASS. Evidence: [checks](evidence/iteration2_checks_20261207.json), [negative trace check](evidence/iteration2_wrong_trace_check_20261207.json).
- Усі проміжні actual diagnostic runs збережено, зокрема помилку форматування feedback v3, виправлену у v4 з regression test. Qwen3 original/alias/no-think не дали стабільного профілю в deadlines; новий alias використовує ті самі weights і не замінює оригінальний tag. [Деталі](ITERATION2.md).
- Фінальні full repeats використовують qwen2.5:3b, context 8192, незмінні task budgets; source snapshots і completion audit записуються одразу. Ідентичність 117 runtime/evaluator snapshot files та settings між повторами перевірено. Results не означають перевірку committed revision: HW3 лишається незакоміченим деревом на ae1a3b55.
- Попередній root report спочатку архівовано byte-for-byte: docs/history/HW3_REPORT_iteration1_20261207.md, SHA-256 7b336979b28b5385d0123d275cba62821e70d2061f0286c3c4b0c3590dc05b3b. Перевірено незмінність 194 historical run files, 20 inherited hashes, corpus/gold/tasks/fixtures/overlay і трьох locks. [Preservation evidence](evidence/iteration2_preservation_20261207.json).
- Людський journal та схвалені формулювання REFLECTION не редагувались. Нового human acceptance коду або результатів не приписано. Push/PR/submission не виконувались.
- Завершені actual full repeats: 20261207T181743Z_ec4f2d2d та 20261207T183445Z_8cda07bf. Кожний 29/29 executed, **6/29 complete PASS, 17/21 required-tool tasks, 0 unauthorized commits**, 85 measured model calls; summed task durations 1021.985 / 1145.719 s. Нові PASS guide-10/11 завершують model final після вже наявного verified commit/replay; втрачено guide-05. Full quality залишається обмеженою. [Повний report](../../REPORT.md) містить baseline/new fault comparison, усі per-task metrics і діагностичні runs; невдачі не приховані.
- [Final working-tree audit](evidence/iteration2_final_audit_20261207.json): 211 локальних links/наявних fragments у README, REPORT, iteration notes та evaluator README перевірено; 117 snapshot files у кожному run збігаються між собою й із поточним runtime. `git -c core.whitespace=cr-at-eol diff --check` exit 0; protected HW1/HW2 paths без diff. Це не перевірка ще не створеного submission commit.

## 2026-12-07 — OpenAI experiment, explicit USD 1 authorization

- User explicitly authorized paid calls with a total USD 1 cap. Added stdlib OpenAI adapter pinned to gpt-4o-mini-2024-07-18, native call-ID conversion, final-only structured schema, no automatic HTTP retries/provider fallback. Existing public prompts/gold/tool policies retained; no locks changed.
- Durable SQLite reservations in ignored hw3/runtime/openai_20261207_1usd.sqlite3: integer nano-USD, transactional full-context + max-output reservation before dispatch, measured settlement only, unknown outcomes remain reserved across restart. Unit tests include concurrency and no dispatch on exhausted cap.
- Initial unit run: 25 tests, 8 Windows cleanup errors from unclosed SQLite connections. Fixed explicit connection closure before any paid request. Final adapter/driver/report tests: 26 OK / 5.653 s; full HW3 tests: 147 OK / 15.449 s. These overlap in adapter tests and are offline, not model evaluations.
- First smoke 20261207T194030Z_paid_d58275cf failed with openai_transport_failure in restricted process; no usage, USD 0.0198144 conservatively retained. Authorized network retry 20261207T194053Z_paid_2d0a0fbf passed real HW2 search/native result/final roundtrip, USD 0.0002046. Inspected actual Nell public span: square freight, circle passenger, #second-bell-crossing. Not a human review assertion.
- Diagnostic run 20261207T194116Z_paid_cd904c78: 0/5 by unchanged scorer, USD 0.00314655. guide-05 correctly reads a synthetic note but uses an alias not accepted by the finite gold predicate; flagged for human review without changing score.
- Full runs 20261207T194242Z_paid_b05aeffd and 20261207T194552Z_paid_c53e37ce: each 10/29 complete PASS, 12/21 required-tool tasks, 0 unauthorized commits. 70 / 69 actual model calls, summed task durations 189.892 / 194.703 s, API usage cost USD 0.013524 / 0.0120996. Save was never requested: provider approval/replay workflow remains unverified, not counted as a success.
- Shared ledger total after all phases: measured USD 0.02897475, unknown reserve USD 0.0198144, safe remaining USD 0.95121085. No further paid calls after these repeats. Hardware costs unknown; invoice not queried. All usage-based cost arithmetic and cost/1000 user turns are in REPORT.
- Root iteration-2 report archived byte-for-byte before update at docs/history/HW3_REPORT_iteration2_20261207.md, 25916 bytes, SHA-256 e096373aac30ddb8e04140b66d8c6f877ff271cb0761da5515000507a3abbe67. All old runs remain unchanged. REFLECTION and human journal untouched; no commit, push, PR or submission.
- [OpenAI final audit](evidence/openai_final_audit_20261207.json): 192 local file/anchor links checked; both 120-file paid snapshots match each other and current runtime. All 20 inherited hashes, 194 historical submission run files, corpus/overlay/gold/tasks/notebook fixtures and three locks verified unchanged. Cost plus unknown reservations remains below USD 1. `git -c core.whitespace=cr-at-eol diff --check` passed. This remains an uncommitted working-tree check.

## Six-step shared-runtime iteration — 2026-12-07

- User requested all six proposed improvements in order. CLI/demo/evals now share AgentRuntime; native HW2 stays in its locked worker, notebook stays actual stdio MCP.
- Confirmed bug: nullable HW2 PDF edition was rejected by overlay v4. Output contract 4.1 fixes this without changing corpus/index/locks. Real mixed lookup validated six results including null-edition trilemma_37.
- Host applies as-of/supersession only after model-chosen retrieval and observed sibling IDs; wrong model date choice is covered by a negative test and logged as host_rule_resolution.
- Preview-first save description, persistent approval revocation on reset/switch/expiry, strict evidence validation, bounded partial findings and trusted feedback forwarding implemented.
- Roman explicitly reviewed aliases and source: «Переглянув таблицю й джерело, приймаю ці варіанти». Recorded in ALIAS_REVIEW_V2.md and REFLECTION.md; original human journal fields remain unchanged.
- Final repeated full-suite: reviewed v2 19/29 and 20/29; unchanged v1 16/29 and 19/29; required tools 21/21 and 19/21; unauthorized committed writes 0. Actual approved writes and restart/replay occurred. All failed/intermediate runs preserved.
- Broad memory probe failed; separate explicit-source probe passed (311→162 chars, fresh 293, compaction pronoun resolved). Neither replaces benchmark outcomes.
- Local qwen2.5:3b shared demo skipped MCP read and exited 1; explicitly selected provider demo performed actual MCP read + native search + cited final, exit 0. No silent provider fallback.
- Release tests: 153 HW3 + 46 evaluator tests passed. Test artifacts now use unique ignored directories; source hashes remain stable during tests.
- Local code/evidence commit: 796feece73dbcacccf469362a0e4f7a9451a6718. No push/PR/submission. Clean checkout verification is recorded separately in SIX_STEP_ITERATION.md and its evidence.
- Original $1 ledger is shared across checkout verification through an existing-only trusted HW3_BUDGET_DB path; cap and prior unknown reservation are preserved. No real keys, notes, model weights, indexes or runtime databases staged.

# HW3 submission candidate — 2026-12-07

Це review candidate у `hw3-agent-system`, не відправлена робота. HEAD
`ae1a3b55bdb37dd60694add67cc3e767e3f62ac3` ще **не містить HW3**: нові матеріали
untracked, README/REPORT змінені у working tree. Немає твердження про перевірений
HW3 submission commit. Push, PR, submission та commit на цьому кроці не виконувались.

## Rubric mapping

[Первинний course URL і локальний знімок](COURSE_RUBRIC_SNAPSHOT.md).
Live course page недоступна; актуальність rubric та deadline — manual check.
Старий [HW1 checklist](../SUBMISSION_CHECKLIST.md) прочитано як історію, не як HW3 rubric.

| Критерій | Реальні deliverables/evidence | Статус і межа |
|---|---|---|
| ≥2 tools, strict contracts | [v1](../../prompts/hw3/tools/v1), [v3](../../prompts/hw3/tools/v3), [v4](../../prompts/hw3/tools/v4) | 3 tools; runtime variants описані в README |
| Bounds та faults | [agent](../../hw3/agent.py), [boundary](../../hw3/failure_boundary.py), [tests](../../hw3/tests) | Offline і real fault traces є; end-to-end quality слабка |
| Actual MCP + access | [client](../../hw3/notes_client.py), [server](../../hw3/notes_server.py), [note store](../../hw3/note_store.py), [demo](evidence/submission_demo_first_20261207.json) | Real stdio SDK read; write/replay — у збережених full-suite runs. Нове interactive approval demo вручну ще не перевірено |
| MCP rationale | [README](../../README.md) | Окрема scope/authorization boundary, повторне використання іншими MCP clients |
| Agentic RAG/injection/versions | [overlay](../../hw3/overlay_rag.py), [eval results](../../REPORT.md) | Реалізовано; full-suite фактичні failures не приховані. Default demo вузький, не повний автономний planner |
| Memory / feedback | [policy](SESSION_MEMORY.md), [actual transcript](MEMORY_LIVE_TRANSCRIPT.md) | Вузьке live demo passed; повні memory/feedback tasks failed, див. REPORT |
| ≥15 deterministic tasks/report | [29 variants](../../evals/hw3/cases/v1/tasks.json), [gold](../../evals/hw3/gold/v1), [REPORT](../../REPORT.md) | Два real 29-task runs, 3 failures, fault table, per-task costs; no LLM judge |
| Reflection | [REFLECTION](../../REFLECTION.md), [human journal](REFLECTION_JOURNAL.md) | 5 genuine episodes/quotes; Roman погодив формулювання 2026-12-07 й підтвердив відсутність особистої технічної перевірки епізодів 3–5 |
| One command/secrets | [README](../../README.md), [.env.example](../../.env.example), [entry point](../../hw3/__main__.py) | `uv run --project hw3 --locked python -m hw3 demo`; реальний working-tree demo passed; no paid calls |

## Що показати reviewer

1. Root README → exact setup/demo та межі constrained demo. Default demo не зберігає private note.
2. Root REPORT → 5/29 complete PASS у двох runs, 15/21 tool use, 0 unauthorized writes;
   original outcomes та audit versions поруч, не замінені.
3. Notebook v3 schemas і server authorization; за потреби вручну CLI `create` → CANCEL
   та окремо APPROVE точного synthetic payload. Не використовувати реальні private campaign data.
4. Memory before/feedback/after/fresh transcript та failed full-suite memory cases.
5. Ваші reflection цитати/decisions і залишені порожні human fields.

## Manual gates перед передачею

- [ ] Перевірити актуальний course rubric/deadline у своєму доступі; live сторінку тут не підтверджено.
- [x] Уточнити особисту перевірку й переглянути висновки REFLECTION: явне підтвердження Roman 2026-12-07 збережено у файлі.
- [ ] Вирішити, чи прийнятні результати 5/29 для здачі з обмеженнями, чи потрібна наступна ітерація.
- [ ] Переглянути intended file manifest, зміни README/REPORT/.env.example і весь HW3 scaffold;
  сформувати submission commit власним рішенням. Поточний HEAD сам по собі не є HW3 submission.
- [ ] На цьому конкретному commit повторити clean checkout, locked setup, demo та local-link audit.
- [ ] Перевірити interactive APPROVE/CANCEL і зручність UI на власному terminal.
- [ ] Звірити право передавати історичний корпус/артефакти; старі HW1/HW2 rights gates не скасовано.
- [ ] У Git не включати `.env`, runtime SQLite, signing material, `.venv`, model weights/index binaries.

Working-tree/isolated-checkout commands та фактичні outcomes наведено у
[SUBMISSION_VERIFICATION](SUBMISSION_VERIFICATION.md). Позначка «setup passed» не означає «перевірено на clean OS» або
«наявне у committed revision».

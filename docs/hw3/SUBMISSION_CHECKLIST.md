# HW3 submission checklist — six-step iteration, 2026-12-07

Вимоги звірено з наданим автором чотиристорінковим PDF ДЗ №3.
SHA-256: `0d9197b683dafa43541a723ef5a9a7415392be9b94d8d6ee7194f59ffcbb55e7`.
Рубрика: 40 балів, без установленого мінімального pass rate.
[Таблиця балів](COURSE_RUBRIC_SNAPSHOT.md). Оцінку виставляє викладач.

| Вимога | Deliverable | Межа |
|---|---|---|
| Tools/schemas | [3 tools](../../README.md), [output 4.1](../../prompts/hw3/tools/v4_1/DESCRIPTIONS.md) | Strict validation, unknown PDF edition залишається null |
| Limits/faults/idempotency | [runtime](../../hw3/runtime_agent.py), [boundary](../../hw3/failure_boundary.py) | Finite retries, exact approved replay, no invented receipts |
| Actual custom MCP/rights | [client](../../hw3/notes_client.py), [server](../../hw3/notes_server.py) | Реальні stdio subprocess, isolated SQLite, independent signed proof verification |
| Agentic RAG | [overlay](../../hw3/overlay_rag.py), [REPORT](../../REPORT.md) | Model chooses lookup; host applies dates only to seen evidence |
| Memory/feedback | [runtime](../../hw3/runtime_agent.py), [policy](SESSION_MEMORY.md) | Same loop, RAM caps, reset/expiry/scope isolation, new live outcomes in REPORT |
| Tasks/report | [29 cases](../../evals/hw3/cases/v1/tasks.json), [REPORT](../../REPORT.md) | Repeated runs, v1/v2, measured usage, no LLM judge |
| Reflection/review | [REFLECTION](../../REFLECTION.md), [human review](ALIAS_REVIEW_V2.md) | Реальний перегляд таблиці та джерела; особистий запуск CLI не заявлено |
| Repo/launch/secrets | [README](../../README.md), [revision checks](SIX_STEP_ITERATION.md) | Separate locks, one command, private runtime ignored |

Reviewer: виконайте README setup, потім `uv run --project hw3 --locked python -m hw3 demo`;
перевірте exit code, MCP read і citation, потім усі повтори REPORT і fault row deltas.

Ручні дії автора:

- [ ] Особисто перевірити CLI APPROVE/CANCEL на synthetic payload.
- [ ] Вирішити, чи прийнятні фактичні фінальні обмеження REPORT для здачі.
- [ ] Уточнити правила пізньої здачі; PDF не визначає штраф.
- [ ] Перевірити права передавання історичних матеріалів і самостійно виконати push/submission.

Codex не виконує push, PR або здачу. Working-tree/committed checks розділено в
[evidence](SIX_STEP_ITERATION.md). [Попередній checklist](../history/HW3_SUBMISSION_CHECKLIST_before_six_steps_20261207.md)
збережено byte-for-byte; його старі відносні links розраховані на `docs/hw3/`.

# HW3 rubric — локальний знімок, live verification unavailable

Первинне джерело: [курс, Agent System](https://docs.superhuman.com/d/2-AI-Engineering_d0Z0RsMXXN6/3_su3wbUXN#_luhspNUq).
Спроба відкрити сторінку 2026-12-07 через web tool завершилась `not accessible`.
Це не підтвердження поточної редакції сторінки; доступ/актуальність треба перевірити вручну.

Локальне джерело: таблиця «Як курс розподіляє 40 балів» у
`Adventure_Assistant_HW3_Codex_Prompts.md` у головній робочій копії. Автор guide
позначив звірку з курсом датою 2026-12-03. Guide не змінено, його prompts не виконувались.
Нижче перенесено лише критерії й бали, щоб submission не залежав від untracked guide.

| Частина | Критерії | Бали |
|---|---|---:|
| Агент | ≥2 tools зі schemas — 3; steps/timeouts/budget — 4; validation/faults/idempotency — 4 | 11 |
| Власний MCP | Реальний client/server — 4; rights/validation/denial without bypass — 3; rationale — 1 | 8 |
| Agentic RAG і пам'ять | Model chooses retrieval, untrusted instruction/version conflict — 5; memory — 3; feedback — 3 | 11 |
| Задачі та звіт | ≥15 deterministic tasks, results, 3 failures, separate fault table | 2 |
| Рефлексія | Successes/rework — 3; evidence of human review/tests/changes — 3 | 6 |
| Репозиторій | README, one launch command, secrets outside Git | 2 |
| Разом | Оцінку призначає викладач, не цей checklist | 40 |

## Уточнення за наданим PDF, 2026-12-07

Автор надав оригінальний чотиристорінковий PDF ДЗ №3. Його прочитано під час
mentor review; таблиця 40 балів вище збігається з PDF. SHA-256:
`0d9197b683dafa43541a723ef5a9a7415392be9b94d8d6ee7194f59ffcbb55e7`.
Файл: «Домашні завдання _ 2 потік _ AI Engineering · Домашнє завдання 3 - Superhuman Docs.pdf».
Вимоги не встановлюють мінімального full-suite pass rate і не вимагають ідеальної
точності. Натомість потрібні відтворювані фактичні результати, обмеження, failure
analysis, власний MCP, safety, memory/feedback і людський review. Live web page
не перевірена; PDF є наданим джерелом. Правила штрафу за пізню здачу в ньому не визначені.

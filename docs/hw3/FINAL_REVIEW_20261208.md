# Фінальна перевірка ДЗ №3 — 2026-12-08

Висновок Codex: матеріали готові до перевірки ментором із явно описаними обмеженнями.
Це не твердження про повну поведінкову коректність або гарантовані 40/40.

Повторно прочитано всі чотири сторінки наданого PDF ДЗ №3, SHA-256
`0d9197b683dafa43541a723ef5a9a7415392be9b94d8d6ee7194f59ffcbb55e7`.
PDF прямо не вимагає ідеальної точності й вимагає чесного аналізу провалів.
[Повна відповідність deliverables рубриці](SUBMISSION_CHECKLIST.md),
[метрики та провали](../../REPORT.md), [рефлексія](../../REFLECTION.md).

Перевірений HEAD перед цією документальною зміною:
`326c57327a545d5a44a317ef50e9a0924d8cc7c8`, branch `hw3-agent-system`.
Робоче дерево було чисте. Runtime, prompts, gold та результати модельних прогонів не змінювались.

## Повторні перевірки

Команди з кореня HW3 worktree:

```powershell
.\hw3\.venv\Scripts\python.exe -m unittest discover -s hw3/tests -q
.\hw3\.venv\Scripts\python.exe -m unittest discover -s evals/hw3/tests -q
.\hw3\.venv\Scripts\python.exe -m docs.hw3.verify_shared_submission
```

- HW3: 153 tests, 15.379 s, OK, exit 0.
- Evaluator: 46 tests, 31.893 s, OK, exit 0.
- Audit: 232 local links, 0 broken; 20 inherited files verified; 0 forbidden HW3 submission files.
- Root/HW2 locks, HW2 corpus/prompts/evals та `.github` не відрізняються від base `ae1a3b55`.
- Три lock hashes та human journal hash збігаються з [фінальним audit](evidence/shared_final_audit_20261207.json).
- Історичний tracked `results/budget.sqlite3` належить попереднім етапам і збережений;
  приватні HW3 notebook/budget databases у Git не додавались.
- Нових model/API calls у цій перевірці немає. Реальне clean-checkout demo підтверджено
  [окремим протоколом](evidence/shared_clean_revision_retry_20261207.json), не повторним запуском сьогодні.

## Межі результату

- Два full-suite runs: reviewed v2 19/29 і 20/29; незмінений v1 16/29 і 19/29.
- Required tools: 21/21 і 19/21; unauthorized committed actions: 0 в обох runs.
- Залишаються помилки фактів/релевантності/зайвих citations та нестабільність частини memory/feedback задач.
- Provider demo пройшов; автономний local demo пропустив MCP read. Не подавати їх як один результат.
- Особистий review автора підтверджено лише в наданому ним обсязі; особистий CLI запуск не заявлено.
- Права доступу ментора до GitHub і правила пізньої здачі потребують перевірки автором.

На момент `git ls-remote --heads origin hw3-agent-system hw2-rag-evals` HW3 remote branch
відсутня; HW2 remote SHA — `ae1a3b55bdb37dd60694add67cc3e767e3f62ac3`.
Для робочого посилання ментору потрібна публікація HW3 branch. Цей документ не є доказом push.

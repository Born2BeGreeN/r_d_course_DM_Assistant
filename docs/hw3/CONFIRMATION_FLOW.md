# Підтвердження save_session_note

Реалізовано host-side gate; реальні записи та MCP ще вимкнені. Поточний agent
не отримав нового write tool. Платних чи локальних model calls на цьому кроці немає.

Перевіряти контракт: [v2/DESCRIPTIONS.md](../../prompts/hw3/tools/v2/DESCRIPTIONS.md).
Код: [confirmation.py](../../hw3/confirmation.py),
[note_authorization.py](../../hw3/note_authorization.py).

З кореня HW3 worktree в інтерактивному PowerShell:

```powershell
C:/PROJECTS/r_d_course_DM_assistant/.venv/Scripts/python.exe -m hw3.confirmation --demo
```

Використовуйте лише вигадані нотатки. Principal — `demo-principal`; доступні
`demo-campaign` та `demo-campaign-2`. Вибір поточної кампанії явний і необов'язковий.
Якщо його пропустити, CLI окремо запитає кампанію, заголовок та текст. Порожнє
обов'язкове значення скасовує дію. Демонстраційний CLI вводить текст одним рядком;
gate і preview також підтримують текст із переносами рядків.

Після точного JSON preview введіть показану команду APPROVE з ID і nonce.
Enter або CANCEL скасує дію. Підтвердження за замовчуванням немає; piped input
не дозволений. Навіть після схвалення демо нічого не записує й не показує токен.
Дозвіл діє максимум 120 секунд від створення запиту. Зміна будь-якого поля
вимагає нового preview та схвалення; скасований/прострочений запит не відновлюється.

Offline policy tests автоматично імітують окремий terminal input; це **не рішення
людини**. [Артефакт демонстрації](evidence/confirmation_policy_20261205.json)
показує request, missing fields, preview, cancel, зміну payload, відкликання старого
дозволу, нове схвалення та повтор квитанції. Fake store існує лише в тестовому модулі.
Події requested_call, approval, attempt та committed_write розділені; commits
у цьому артефакті позначені simulated. Жодних реальних session data немає.

Наступний MCP-крок має незалежно перевіряти підпис, principal, доступ до кампанії,
hash, строк дії та актуальне відкликання, і атомарно зберігати нотатку з квитанцією.
Потрібен довірений durable approval ledger із серіалізацією revocation/commit;
поточний in-memory gate цього не підміняє. Тести не доводять crash durability.

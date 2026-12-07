# Компактний prompt і retrieval budgets · 2026-12-05

На запит користувача перевірено повний HW3 retrieval workflow з окремою
компактною версією prompt. **Обидва профілі failed / model_output_limit**.
Позитивний результат попереднього мінімального synthetic tool probe не
переноситься автоматично на цей agent workflow.

## Зміни

- Нові `prompts/hw3/agent_v2.txt` і `search_native_v2.txt`; v1 не переписано.
- Розмір system + native description: **1989 → 997 UTF-8 bytes**.
  System: 1517 → 744; description: 472 → 253.
- Додано явний `--prompt-version v1|v2` в agent і capability_smoke; default — v1.
- Строгі tool schemas, scope, retrieval parameters, output validation,
  Ukrainian final JSON, citations, budgets і блокування writes збережено.
- Stop event тепер фіксує prompt version/hash, tools hash і limits.
  Немає keyword routing, scripted live adapter, pre-run retrieval або читання labels.

В обох прогонах однакова встановлена `qwen3:4b`, Ollama **0.40.13**, digest
`359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7`.
Thinking — default, model/template не змінено. Запит такий самий, як у попередньому
capability smoke: square ledger mark Nell Vey, document_id=dm_redwater_nell_vey.
Запит є development probe, не незалежним held-out тестом.

## Фактичні результати

| Поле | Профіль A | Профіль B |
|---|---:|---:|
| Context | 16384 | 16384 |
| Output cap / model turn | 1024 | 2048 |
| Model timeout, s | 90 | 150 |
| Overall deadline, s | 210 | 330 |
| Max model turns / tool attempts | 3 / 2 | 3 / 2 |
| Aggregate reservation ceiling | 32768 | 32768 |
| Model retries | 0 | 0 |
| Actual prompt tokens | 484 | 484 |
| Actual output tokens | 1024 | 2048 |
| Charged reservation | 7257 | 8281 |
| Час до stop, s | 61,563 | 145,687 |
| Виконані tool attempts | 0 | 0 |
| Stop reason | model_output_limit | model_output_limit |

Оригінальні reports: [A](evidence/capability_20261205_65c6afdf.json),
[B](evidence/capability_20261205_4c68dac0.json).
Обидва зупинилися після першої відповіді моделі; actual token counts надані Ollama.
Tool dispatcher не виконував пошук, тому нових retrieval results або перевірених
цитат немає. Код повернув явне повідомлення про відсутність підтверджених даних.
Raw model content/hidden reasoning не логували, тому їхній зміст не приписуємо
моделі за token counts. Native call не був прийнятий і виконаний; ці reports
не доводять відсутності можливих невалідних/незавершених call fragments у raw output.

Prompt SHA-256:
`e2e8d193d934d0b2d19cd20f89e53476a0f4c49f76ac8cdd131473f9df408185`.
Native tools SHA-256:
`cb72e2595697dd913d022b06dd2a6d23f5b32df15caf54cffc3e5f450225a921`.
Prompt/tool hashes однакові між A і B; змінено тільки output/time budgets.
Попередній v1 probe мав 655 prompt tokens, поточний v2 — 484. Це спостережене
зменшення, не доказ покращення якості або незалежний performance benchmark.

## Висновок

Просте скорочення інструкцій і підвищення output cap до 2048 **не дало робочого
профілю**. Default не змінено на v2, більших або необмежених повторів не запускали.
Ці failures відбулися до виконання retrieval, тому їх не можна назвати помилками
індексу HW2 або доказом відсутності потрібного фрагмента в корпусі.

Наступний діагностичний крок — мінімальний prompt із справжнім search_adventure,
без загального agent final-JSON контракту, щоб відокремити складність tool/schema
від загальних інструкцій агента. Це пропозиція наступного експерименту, не
встановлена причина failures. Попередній native synthetic probe уже довів лише
базовий обмін call/result/final, а не повний retrieval workflow.

## Відтворення та checks

Команда профілю B з кореня worktree; вона виконує локальні model calls:

```powershell
uv run --project hw3 --locked python -m hw3.capability_smoke --model qwen3:4b --prompt-version v2 --context-tokens 16384 --output-tokens 2048 --model-timeout 150 --deadline 330 --model-turns 3 --tool-attempts 2 --model-retries 0 --token-ceiling 32768
```

Для A: output=1024, model-timeout=90, deadline=210; решта параметрів ті самі.
**37 offline tests пройшли**, включно з новими перевірками allowlisted prompt
selection, незмінної tool schema/no-tool decision та supported partial при budget
exhaustion у v2. Усі 20 inherited hashes збігаються, inherited Git diff порожній.
Old locks, labels, corpus, PDFs, workflow та історичні results незмінні.
Жодних paid calls або session writes. Human fields журналу не заповнювалися агентом.

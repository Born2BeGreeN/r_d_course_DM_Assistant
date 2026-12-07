# Перевірка qwen3:4b · 2026-12-05

Подальша окрема [мінімальна перевірка native tools](NATIVE_TOOL_COMPATIBILITY.md)
пройшла успішно. Вона підтверджує базовий tool protocol, але не скасовує
наведені нижче failures повного агента.

Перевірка на запит користувача після локального встановлення моделі. Гілка
`hw3-agent-system`, окремий worktree; база HW2 та історичні evidence незмінні.

Фактично встановлена `qwen3:4b`, digest
`359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7`,
Ollama 0.40.13. `ollama show` повідомляє 4.0B, Q4_K_M, completion/tools/thinking.
[Metadata /api/show](evidence/qwen3_metadata_20261205.json) оголошує
thinking.values=[true], default=true. Тому запит `think=false` не є доказом
фактичного вимкнення thinking у цій локальній комбінації runtime/model.

## Фактичні прогони

Запит однаковий: square ledger mark Nell Vey, document_id=dm_redwater_nell_vey.
Використано справжній Ollama adapter та справжній read-only HW2 tool, без scripted
adapter і без benchmark labels. Приховані міркування не зберігалися.

| Профіль | Результат | Використання tokens | Час до stop |
|---|---|---|---|
| default thinking, context 32768, output 768 | model_output_limit; 0 tool attempts | 655 input + 768 output | 56,531 s |
| requested thinking off, context 32768, output 768 | model_output_limit; 0 tool attempts | 655 input + 768 output | 83,625 s |
| default thinking, context 16384, output 2048, 180 s/model attempt | overall_deadline; 2 model timeouts; 0 tool attempts | actual usage недоступне; reserved estimate 18564 | 360,000 s |

Оригінали: [default](evidence/capability_20261205_da3f088c.json),
[requested off](evidence/capability_20261205_e451ecfc.json). Обидва failed;
жодної фінальної відповіді або native-tool roundtrip не підтверджено цими прогонами.
Обидва вичерпали output cap; не стверджуємо, які саме приховані міркування генерувалися.

[Третій профіль і повний журнал](evidence/capability_20261205_9ace1513.json):
4 model turns / 4 tool attempts maximum, aggregate token ceiling 65536,
context 16384, output 2048, model timeout 180 s, deadline 360 s, один retry.
Перша спроба моделі завершилася timeout через 180,015 s, друга — через 179,985 s.
Після загального deadline нових викликів не було. Actual tokens у перерваних
відповідях недоступні, тому reservation не видається за фактичну генерацію.
Загалом три прогони: чотири model attempts, нуль виконаних tool attempts,
нуль прийнятих фінальних відповідей. Це результат одного smoke-сценарію,
не оцінка загальної якості моделі й не доказ відсутності native tool support.

Під час 32768-context запуску `ollama ps` показував 7,9 GB та 71%/29% CPU/GPU;
для 16384 — 5,4 GB та 56%/44%. Це snapshots runtime, не незалежний performance benchmark.

## Зміни для відтворення

`capability_smoke.py` тепер приймає `--model`, `--thinking` та всі параметри Limits,
зберігає profile і cited_evidence_ids. Критерій pass вимагає фактичного citation ID
у фінальній відповіді, а не лише отриманих фрагментів. `agent.py` також приймає
`--thinking`; adapter надсилає explicit bool лише за явного вибору on/off,
default залишає рішення Ollama. Попередні defaults не змінено і модель не
перемикається автоматично. Файли prompts та locks не змінено.

Додано два offline adapter tests: передача thinking без зміни budgets і заборона
generation до local inspection. Всього 30 offline tests пройшли.
Усі 20 inherited hashes збігаються; успадкований Git diff порожній.
Платних або зовнішніх model calls не було.

## Висновок і наступний крок

Модель встановлена й локальний inference запускається, але **наш повний
native-call → validated-result → final-answer workflow на ній не підтверджено**.
Ліміти output/deadline спрацювали без вигаданих відповідей або цитат.
Збільшення output cap у перевіреному профілі не розв'язало проблему — отримано timeout.

Не рекомендуємо оголошувати qwen3:4b робочим профілем за цими результатами.
Наступна окрема задача — ізолювати сумісність локального runtime/template із
thinking control та native tools на мінімальному probe, після чого перевірити
готовий agent workflow повторно. Це гіпотеза для діагностики, не доведена причина
failure. Встановлену модель, Ollama service, default model та бюджети агента
автоматично не змінювали. Нова перевірка потребує окремого запуску, а не
перезапису збережених failures.

Для точного відтворення третього профілю з кореня worktree:

```powershell
uv run --project hw3 --locked python -m hw3.capability_smoke --model qwen3:4b --context-tokens 16384 --output-tokens 2048 --model-timeout 180 --deadline 360 --model-turns 4 --tool-attempts 4
```

Ця команда повторить реальні локальні model calls; автоматичного повторного
запуску після діагностики не виконували. Human decision лишається за користувачем.

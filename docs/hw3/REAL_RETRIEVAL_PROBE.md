# Мінімальний probe справжнього search_adventure · 2026-12-05

Подальший [compact packing + final budget probe](PACKING_FINAL_BUDGET.md)
завершився успішною цитованою відповіддю. Нижче збережено початковий failure.

**Production schema + native call + реальний retrieval підтверджені.**
Фінальна відповідь моделі не завершена: повний probe має status=failed,
stop_reason=model_output_limit. [Оригінальний report](evidence/retrieval_probe_20261205_01615fcb.json),
[звірка джерела](evidence/retrieval_probe_source_20261205_01615fcb.json).

## Постановка

На прямий запит користувача інструмент перевірено без загального agent prompt,
action routing і вимоги final JSON. Новий `hw3/retrieval_probe.py` використовує
справжній OllamaAdapter та `SearchAdventure`/окремий locked HW2 worker.
Інструкції — `prompts/hw3/retrieval_probe_v1.json`, version 1.0.0.

Моделі передано **незмінену production input schema** search_adventure v1.0.0
і короткий description search_native_v2. Native tools hash:
`cb72e2595697dd913d022b06dd2a6d23f5b32df15caf54cffc3e5f450225a921`.
Це та сама схема, що в compact agent smoke, не спрощена тестова копія.

Короткий англомовний запит явно задає query `square ledger mark` та
filters `{"document_id":"dm_redwater_nell_vey"}`. Виклик мала сформувати модель;
до отримання native call пошук не запускався. Input перевірено схемою та на
відповідність заданим query/scope. Невалідні аргументи не виправляються автоматично.
Це контрольований development probe із заданими аргументами, не доказ самостійного
формулювання пошукового запиту агентом. Benchmark labels не читалися.

## Фактично отримано

Модель qwen3:4b, Ollama 0.40.13, digest
`359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7`.
Thinking default; template/service не змінювалися.
Context=4096, output cap=1024/turn, максимум 2 model calls і 1 tool attempt,
model timeout=75 s, tool timeout=30 s, overall deadline=180 s, retries=0.

| Етап | Результат | Час | Input/output tokens |
|---|---|---:|---:|
| Model turn 1 | 1 native call, точні query/filters, done_reason=stop | 33,672 s | 314 / 743 |
| search_adventure | schema-valid ok, 5 реальних фрагментів | 4,110 s | — |
| Model turn 2 після tool result | done_reason=length, visible content порожній | 52,593 s | 1662 / 1024 |
| Разом | model_output_limit | 90,375 s | 1976 / 1767 |

Повний валідований результат передано як role=tool із tool_name=search_adventure;
попередній native assistant call також включено. Жодного generated HW2 answer,
hardcoded final answer або scripted model adapter у live path не було.
Hidden reasoning не зберігалося; за token counts не робимо висновків про його зміст.

Перший результат: `chunk_c347c9b872119b746e2e133b`, version=1.0,
`data/hw2/html/redwater-nell-vey.html#second-bell-crossing`,
section **The second-bell crossing**:

> The square beside the ledger entry means freight; a circle marks a passenger.

Усі п'ять excerpt-ів звірено з frozen chunks; source hash першого фрагмента
збігається з raw HTML. Отже, потрібний факт був у реальному tool result.
Твердження про значення позначки походить із перевіреного джерела, **не** з
фінальної відповіді моделі: її не отримано.

## Висновок

Схема search_adventure, native serialization аргументів, validation, locked HW2
worker і повернення evidence працюють у цьому мінімальному запиті. У цьому
прогоні зупинка відбулася вже **на формуванні відповіді після retrieval**.
Це не доводить працездатності повного агента або загальної якості відповідей;
попередні failures збережені без переписування.

Наступний окремий експеримент може перевіряти компактніше пакування tool result
та бюджет саме фінального turn. У цьому кроці evidence не скорочували,
не підставляли відповідь і не запускали повторів із більшими лімітами.

## Відтворення та checks

Із кореня HW3 worktree (реальні локальні model calls):

```powershell
uv run --project hw3 --locked python -m hw3.retrieval_probe
```

Окремий report створюється exclusive create. Запис публічного tool result дозволено
лише для цього явного development probe; звичайні runtime logs лишаються sanitized.
**40 offline tests пройшли**, зокрема production-schema identity, відсутність
pre-run retrieval, передача exact tool feedback, відхилення scope drift і prose calls.
Усі 20 inherited hashes збігаються; inherited Git diff порожній. Старі locks,
workflow, labels і frozen data не змінено. Paid calls і session writes відсутні.

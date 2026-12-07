# Мінімальна перевірка native tools · 2026-12-05

**Результат: passed / verified_roundtrip.**
[Оригінальний JSON](evidence/native_probe_20261205_c8778455.json).

Фактична модель **qwen3:4b**, digest
`359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7`,
Ollama **0.40.13**. Модель, service, template і locks не змінювалися.

Runner `hw3/native_probe.py` використовує справжній OllamaAdapter. Англомовна
tool schema та короткі інструкції — `prompts/hw3/native_probe_v1.json`, version 1.0.0.
Синтетичний read-only tool `get_probe_value` приймає лише `{"key":"alpha"}`.
Випадкове значення створюється тільки після валідованого call. Це diagnostic
fixture, не факт пригоди, benchmark label або scripted model adapter. HW2 не запускався.

Спостережено один native call у `message.tool_calls` із правильним key.
Input/output перевірено строгими схемами. Результат передано через `role=tool`,
`tool_name=get_probe_value` разом із попереднім native assistant call.
Фінальна відповідь точно збіглася з очікуваною: **`Код: a2a24544d4874784`**.
Значення не було в початковому запиті, тому перевірено використання tool feedback.

| Крок | Час | Input tokens | Output tokens |
|---|---:|---:|---:|
| Native call | 43,000 s | 222 | 758 |
| Final answer після tool result | 34,172 s | 278 | 378 |
| Разом | 77,172 s | 500 | 1136 |

Контекст 4096, output cap 1024/turn, максимум 2 model calls, timeout 75 s/call,
deadline 150 s, retries 0. Обидві відповіді мали done_reason=stop.
Counts фактичні, не оцінка видимих слів. Hidden reasoning не зберігали.
Report містить тільки counts, публічний template, metadata, валідовані synthetic
arguments/result і exact final. Невалідний final content runner не записує.

Фактичний template прочитано через `/api/show` і збережено в evidence із SHA-256
`2d54db2b9bb29ce7db54fea63a891f5859603813c555b1f88b5e0994652897f9`.
Він підтримує `.Tools`, `.ToolCalls` і tool messages, а початок assistant response
містить `<think>` без умови на вимкнення thinking. Metadata: values=[true], default=true.
Власний template не підставляли. Протокол звірено з
[офіційним tool-calling flow](https://docs.ollama.com/capabilities/tool-calling)
та [thinking controls](https://docs.ollama.com/capabilities/thinking).

**Базова сумісність native tools підтверджена на цьому запиті.** Це не доводить
працездатності повного агента з retrieval, довшими prompts і strict final JSON.
Попередні [три failures](QWEN3_VALIDATION.md) збережено. Оскільки одночасно
спрощено задачу та змінено context/output settings, успіх не приписуємо лише
одному параметру. Вузьке місце повного workflow ще потрібно ізолювати.

Відтворення з кореня HW3 worktree (реальні локальні model calls):

```powershell
uv run --project hw3 --locked python -m hw3.native_probe --model qwen3:4b
```

Новий report створюється exclusive create. Transport отримав тільки read-only
endpoint `/api/show` у allowlist. Жодних paid calls, session writes, HW2 generation
або змін dependencies. **34 offline tests пройшли**: нові чотири перевіряють
native roundtrip із динамічним значенням, відхилення prose call, extra arguments
та відсутність retry після timeout. Усі 20 inherited hashes збігаються,
успадкований Git diff порожній. Людські рішення журналу збережено.

Наступний крок — компактний agent profile і повтор повного retrieval roundtrip.
У цьому кроці повний агент повторно не запускався, defaults не змінені.

# Compact tool result і фінальний бюджет · 2026-12-05

**Мінімальний реальний retrieval roundtrip пройшов: cited_roundtrip.**
[Оригінальний report](evidence/retrieval_probe_20261205_7be40879.json).
Це успіх контрольованого probe зі справжнім HW2, не загальна оцінка автономного агента.

## Реалізація

`hw3/packing.py` додає deterministic `compact_v1`. Перед пакуванням повний
search_adventure output проходить незмінену production schema. Модель отримує
внутрішню context-view, а не новий зовнішній tool contract:

- Розглядаються лише перші 3 hits у retrieval order; жодного reranking за питанням.
- Поля: chunk_id, document_id, version, literal excerpt prefix до 480 символів,
  excerpt_truncated. Успішний JSON payload обмежено 2400 UTF-8 bytes.
- Hit, що не вкладається, пропускається. Усі пропущені IDs явно наведено в
  omitted_chunk_ids; ці IDs не можна використати як citations у model final.
- Повний result не мутується. Titles, повні excerpts і locators залишаються на
  host для citation rendering/перевірки. У цьому явному public development report
  записані і full result, і model view; приватні runtime logs містять лише metadata.
- Error envelopes не переписуються; empty result залишається empty.

Англомовна специфікація — `prompts/hw3/packing_v1.txt`. Політика не знає нічого
про Nell Vey, benchmark labels або очікувану відповідь. Обрізання може прибрати
потрібний факт для інших питань; воно не означає відсутності факту в джерелі.

`Agent` і capability_smoke мають явний `--feedback compact_v1`. Default `full`
збережено для відтворення історії. Додано незалежні `--final-output-tokens` та
`--final-model-timeout` (0 означає успадкувати звичайний turn budget).
В агентному циклі вони застосовуються до model turns **після tool attempt**:
це бюджет post-tool stage, а не примусова заборона моделі зробити наступний call.
Aggregate tokens, context limit, attempts і overall deadline залишаються чинними;
новий output reserve враховується **до** наступного model call.

Мінімальний retrieval_probe має `--feedback`, `--final-output-tokens`,
`--final-timeout`. Він завжди дозволяє лише 2 model calls, 1 tool attempt, 0 retries.
Перший turn незмінний: 1024 output tokens / 75 s. У перевіреному профілі фінальний:
1536 output tokens / 105 s. Tool timeout=30 s; overall deadline=210 s.
Context=4096. Agent prompt v1/v2, tool schema, HW2 і model/template не змінено.

## Реальний результат

qwen3:4b, Ollama 0.40.13, digest
`359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7`.
Запит і prompt ті самі, що у [попередньому probe](REAL_RETRIEVAL_PROBE.md).

| Показник | Раніше: full | Тепер: compact_v1 |
|---|---:|---:|
| Tool payload, UTF-8 bytes | 4785 | 1837 |
| Hits, показані моделі | 5 | 3 |
| Final prompt tokens | 1662 | 890 |
| Final output cap | 1024 | 1536 |
| Actual final output tokens | 1024, length | 872, stop |
| Загальний час | 90,375 s | 69,734 s |
| Результат | model_output_limit | cited_roundtrip |

Поточний перший turn: 29,984 s, 314 input / 743 output tokens; реальний retrieval:
2,625 s; фінальний turn: 37,125 s, 890 input / 872 output. Один native call,
валідовані input і full output, packed view передано через role=tool.
Загалом input=1204, output=1615. Це фактичні API counts, не оцінка видимого тексту.

Модель відповіла дослівно:

> Квадратний знак у лідері Нелл Вей означає вантаж (chunk_c347c9b872119b746e2e133b).

Факт «вантаж» підтримується першим фрагментом. Водночас **«у лідері» — невдалий
переклад ledger**; правильно «в обліковій книзі». Прийняття citation/protocol не
видається за повну мовну або семантичну якість. Human review ще не заповнений.

Перший excerpt повністю збережений у compact view. Локатор:
`data/hw2/html/redwater-nell-vey.html#second-bell-crossing`, version=1.0,
section The second-bell crossing. Джерело: “The square beside the ledger entry
means freight; a circle marks a passenger.” Окремий source-check receipt звіряє
literal prefixes, returned IDs та raw source hash без зміни original report.

Це одночасна зміна packing і final budget. Не стверджуємо, що саме більший cap
був необхідний: фактично final використав 872 tokens, менше попереднього cap.
Час залежить також від cache/hardware; це не ізольований performance benchmark.
Незалежний quality evaluation на нових питаннях не проводився.

## Відтворення

З кореня worktree; команда виконує локальні model calls:

```powershell
uv run --project hw3 --locked python -m hw3.retrieval_probe --feedback compact_v1 --final-output-tokens 1536 --final-timeout 105
```

Загальний Agent також підтримує ці механізми, наприклад `--feedback compact_v1
--final-output-tokens 1536 --final-model-timeout 105`. Його conservative context
reservation залишається окремим від context=4096 цього diagnostic probe.
Повний загальний Agent із v1/v2 prompt live повторно не перевірявся: попередні
failures до tool call не виправляються самим post-tool packing.

**46 offline tests пройшли**: immutable full result, literal prefixes/order,
Unicode byte cap, omission accounting, error/empty handling, окремий post-tool
budget і reservation перед model call, відхилення citations на omitted hits.
Усі 20 inherited hashes збігаються, inherited Git diff порожній. Locks, labels,
frozen corpus і historical results збережені. Paid calls та session writes відсутні.

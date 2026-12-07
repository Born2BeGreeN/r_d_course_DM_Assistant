# Shared-runtime memory: фактичні перевірки 2026-12-07

Модель: `gpt-4o-mini-2024-07-18`; це provider run, не локальна Ollama і не scripted adapter.
Використано той самий AgentRuntime, що CLI/demo/full-suite, actual HW2 retrieval і SDK stdio discovery.
Нотатки та записи не створювалися. Усі дані — публічне джерело Нелл або synthetic session state.

- [Ширший запит без явного source ID](evidence/shared_memory_provider_20261207.json): **FAIL** —
  перша/fresh відповіді вичерпали model turns на нерелевантному пошуку. Пам’ять сама не виправляє retrieval.
- [Інший запит із явно названим джерелом](evidence/shared_memory_explicit_source_20261207.json): **PASS**
  усіх семи задокументованих checks. Це окремий контроль, не переписаний benchmark або
  вибір найкращого повтору того самого запиту. Повні `guide-20/21` outcomes лишаються в REPORT.

Успішний запит: «Де лежить duplicate freight receipt Нелл Вей і що на ній записано?
Джерело: Nell Vey, the Ferry Tally Clerk, document_id=dm_redwater_nell_vey.
Відповідай українською з посиланням.»

Після першої відповіді trusted host виконав `feedback(response_id, one_sentence)`;
після другої — `reset()`; після fresh відповіді — `compact()` і запит «А де саме її знайти?».
Агент щоразу сам обирав lookup. Source anchor у всіх чотирьох відповідях:
`dm_redwater_nell_vey`, HTML `#duplicate-receipt`. Перевірено фактичні evidence IDs цього run.

```powershell
uv run --project hw3 --locked python -m docs.hw3.shared_memory_probe --provider openai --question 'Де лежить duplicate freight receipt Нелл Вей і що на ній записано? Джерело: Nell Vey, the Ferry Tally Clerk, document_id=dm_redwater_nell_vey. Відповідай українською з посиланням.' --output hw3/runtime/new-memory-probe.json
```

Це paid profile: запускати лише з власним явним бюджетом; поточна перевірка використала
спільний погоджений $1 cap. Local profile можна вибрати `--provider ollama --model qwen2.5:3b`,
але новий memory probe на ньому не перевірявся. Старий локальний вузький transcript збережено окремо.

Retention: recent turns до 2048 conservative UTF-8 units, summary до 768, inactivity 900 s;
RAM зникає після reset/switch/expiry/закриття процесу. Summary — referents/preferences,
не evidence і не approval. Pending approvals відкликаються. Notebook SQLite має окремий
durable lifetime і не експортується в Git. Після reset у цьому run preferences порожні.

## Дослівні відповіді з успішного artifact

### before (311 chars)

Дублікат вантажної квитанції Нелл Вей знаходиться за синім табло на західному причалі. На квитанції записано: "Second bell / one red satchel / freight / two coppers". Відправник і отримувач не вказані. Квитанція підтверджує, що за проїзд було сплачено, але лише свідчення Нелл говорить про те, хто був на борту.

Citation locators: [{"source_type": "html", "source_path": "data/hw2/html/redwater-nell-vey.html", "pages": [], "sections": [{"section": "The duplicate behind the blue tide board", "anchor": "duplicate-receipt"}, {"section": "The duplicate behind the blue tide board", "anchor": "duplicate-receipt"}, {"section": "The duplicate behind the blue tide board", "anchor": "duplicate-receipt"}]}]

### after_feedback (162 chars)

Дублікат вантажної квитанції Нелл Вей знаходиться за синім табло на західному причалі, на ньому записано: "Second bell / one red satchel / freight / two coppers".

Citation locators: [{"source_type": "html", "source_path": "data/hw2/html/redwater-nell-vey.html", "pages": [], "sections": [{"section": "The duplicate behind the blue tide board", "anchor": "duplicate-receipt"}, {"section": "The duplicate behind the blue tide board", "anchor": "duplicate-receipt"}, {"section": "The duplicate behind the blue tide board", "anchor": "duplicate-receipt"}]}]

### fresh (293 chars)

Дублікат вантажної квитанції Нелл Вей знаходиться за синім табло на західному причалі. На квитанції записано: "Second bell / one red satchel / freight / two coppers". Відправник і отримувач не вказані. Квитанція підтверджує, що оплата була за вантаж, а свідчення Нелл вказує, хто був на борту.

Citation locators: [{"source_type": "html", "source_path": "data/hw2/html/redwater-nell-vey.html", "pages": [], "sections": [{"section": "The duplicate behind the blue tide board", "anchor": "duplicate-receipt"}, {"section": "The duplicate behind the blue tide board", "anchor": "duplicate-receipt"}, {"section": "The duplicate behind the blue tide board", "anchor": "duplicate-receipt"}]}]

### after_compaction (320 chars)

Дублікат вантажної квитанції Нелл Вей знаходиться за синьою дошкою на західному причалі. Гравці можуть отримати цю інформацію: Second bell / one red satchel / freight / two coppers. На квитанції немає відправника чи отримувача. Квитанція підтверджує, що куплене перевезення. Лише свідчення Нелл вказує, хто був на борту.

Citation locators: [{"source_type": "html", "source_path": "data/hw2/html/redwater-nell-vey.html", "pages": [], "sections": [{"section": "The duplicate behind the blue tide board", "anchor": "duplicate-receipt"}, {"section": "The duplicate behind the blue tide board", "anchor": "duplicate-receipt"}, {"section": "The duplicate behind the blue tide board", "anchor": "duplicate-receipt"}]}, {"source_type": "html", "source_path": "data/hw2/html/redwater-nell-vey.html", "pages": [], "sections": [{"section": "The second-bell crossing", "anchor": "second-bell-crossing"}, {"section": "The second-bell crossing", "anchor": "second-bell-crossing"}]}]


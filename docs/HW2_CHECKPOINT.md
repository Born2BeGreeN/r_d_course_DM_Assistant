# HW2 · checkpoint пошуку · 25.11.2026

Перевірено 12 development-питань зі схваленням Roman від 25.11.2026. Хеші labels і reviews, всі прив’язки до джерел та курсова вимога до корпусу пройшли перевірку перед inference. Публічний інвентар містить 34 документи у трьох форматах. Цей індекс охоплює 32 PDF/HTML-документи, 943 чанки. Два Markdown-документи залишаються поза PDF/HTML ingestion.

Для всіх режимів зафіксовано k=5, по 20 кандидатів на гілку, до 20 кандидатів для CrossEncoder, однакові питання, scope та правило ties. Вісім питань мають точний document_id/version, чотири шукають по каталогу. RRF використовує константу 60, CrossEncoder — перевірені int8 ONNX-ваги на CPU.

| Режим | Macro Recall@5 | MRR@5 | Знайдені факти | Середня latency, мс | p50, мс | p95, мс |
|---|---:|---:|---:|---:|---:|---:|
| dense_only | 1,0000 | 0,7986 | 19/19 | 283,6 | 42,5 | 942,4 |
| hybrid | 1,0000 | 0,7250 | 19/19 | 275,2 | 40,2 | 892,2 |
| hybrid_rerank | 1,0000 | 0,8472 | 19/19 | 591,7 | 395,3 | 1381,1 |

Recall питання дорівнює кількості знайдених окремих required_evidence / кількості required_evidence. Альтернативні чанки однієї групи рахуються один раз. MRR питання — 1/rank першого релевантного чанка у top 5, або 0 за відсутності. Macro — середнє по 12 питаннях. Два різні факти, знайдені в одному чанку, можуть закрити дві необхідні групи.

Hybrid погіршив MRR порівняно з dense. Reranking покращив MRR на 0,0486 відносно dense і на 0,1222 відносно hybrid. Recall не змінився. Середня latency reranking приблизно вдвічі більша. Виміряно по одному запуску кожного питання/режиму після трьох warmup-запитів, зі збалансованою ротацією порядку режимів. Latency включає query embedding та ранжування, завантаження моделей і warmup записано окремо. Це малий development-набір для вибору конфігурації пошуку.

Три фактичні відмінності за рангом першого релевантного результату

- **dev04, умови показу журналу Nell Vey.** Dense → hybrid → rerank дали 2 → 3 → 1. Обидва потрібні факти знайдено в усіх режимах.
- **dev12, прийняття чужинців до Hendri.** Ранги 3 → 3 → 1. Reranking підняв потрібний фрагмент на перше місце.
- **dev06, приватне прослуховування сміху.** Ранги 1 → 2 → 2. Hybrid і reranking регресували проти dense, обидва потрібні факти залишилися в top 5.

Обрано **hybrid_rerank** за правилом максимальної macro Recall@5, потім MRR@5, потім простішого режиму за рівних метрик. [Заморожена стратегія для наступних кроків](../results/hw2/checkpoint_20261125/selected_strategy.json) містить точні ID індексу, стратегії, набору фільтрів, хеші питань, схвалень та корпусу. Наступні кроки мають використовувати її параметри й перевіряти відповідність fingerprint.

- Index ID — `09b12e0de4024377152a5f87b929cbd65e4ea6e4eeaaea37b65d1bb0e9f647f6`.
- Strategy ID — `c01879b8ae18ef76092ea213ccb28f0e4cf299856c6de8223434f595818188d6`.
- Filter-set ID — `0ed203205b190506ccd19fd13f22765e5451cf6492f47d4b3a906227bdf2dc79`.

Пороги relevance та abstention мають значення null і статус not_calibrated. Набір складається з answerable-питань, тому калібрування відмови потребує відповідних негативних прикладів. Генерація відповідей на цьому кроці не запускалася. Оцінювання відповідей RAG і held-out test належать до наступних етапів.

[Повний звіт](../results/hw2/checkpoint_20261125/report.json), [36 журналів із кандидатами, рангами та latency](../results/hw2/checkpoint_20261125/queries.jsonl), [таблиця кожного питання з чисельником, знаменником і рангами фактів](../results/hw2/checkpoint_20261125/per_question.csv).

## Перевірка і публікація

Виконано перевірку scorer на перекривних альтернативах, кількох фактах, single-unit hit/miss і нульовому MRR. Offline checker повторно обчислив метрики всіх 36 запусків, звірив ID, source locators, scope, порядок і frozen strategy. Нижче команда перевірки без inference, з кореня репозиторію.

```powershell
$env:UV_CACHE_DIR = Join-Path $PWD '.uv-cache'
$env:UV_PYTHON_INSTALL_DIR = Join-Path $PWD '.tools/python'
& .\.tools\bin\uv.exe run --project hw2 --locked python -m hw2.checkpoint check --output results/hw2/checkpoint_20261125
if ($LASTEXITCODE -ne 0) { throw 'Checkpoint verification failed' }
```

Для нового вимірювання використайте команду run з новим output-каталогом. Існуючий каталог результатів захищено від перезапису. На іншому комп’ютері встановіть uv та виконайте setup із HW2_RETRIEVAL.md, включно із завантаженням джерел, токенізаторів, моделей і build.

Підготовлено точний [список файлів коміту](HW2_CHECKPOINT_FILES.txt). Він включає накопичену реалізацію HW2, схвалені еталони, відтворювані джерела та результати. Локальні ваги, Qdrant-бінарні файли й попередні PDF відсутні у списку.

Команди для вашої публікації гілки

```powershell
if ((git branch --show-current) -ne 'hw2-rag-evals') { throw 'Switch to hw2-rag-evals before publishing' }
git add --pathspec-from-file=docs/HW2_CHECKPOINT_FILES.txt
if ($LASTEXITCODE -ne 0) { throw 'Staging failed' }
git diff --cached --check
if ($LASTEXITCODE -ne 0) { throw 'Staged diff check failed' }
git diff --cached --stat
git commit --only --pathspec-from-file=docs/HW2_CHECKPOINT_FILES.txt -m "Complete HW2 retrieval checkpoint on reviewed development questions"
if ($LASTEXITCODE -ne 0) { throw 'Commit failed' }
git push -u origin hw2-rag-evals
if ($LASTEXITCODE -ne 0) { throw 'Push failed' }
```

Після публікації надішліть посилання на гілку й цей checkpoint у чат курсу.

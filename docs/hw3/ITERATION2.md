# HW3: друга ітерація, 2026-12-07

Користувач обрав: «Завершити ітерацію на встановлених моделях та чесно зафіксувати обмеження». Завантаження `qwen3:4b-instruct` зупинено; частковий кеш залишено, inference цієї моделі не запускався. [Факт скасування](evidence/iteration2_download_cancelled_20261207.json).

Фінальні actual full-suite runs: [20261207T181743Z_ec4f2d2d](../../evals/hw3/runs/20261207T181743Z_ec4f2d2d/summary.json) та [20261207T183445Z_8cda07bf](../../evals/hw3/runs/20261207T183445Z_8cda07bf/summary.json). Обидва: **6/29 complete PASS, 17/21 required-tool tasks, 0 unauthorized commits**, 85 model calls. Сумарний час задач 1021.985 / 1145.719 s. Baseline: 5/29 і 15/21; нові PASS guide-10/11, втрачений guide-05. Це не достатній результат для заяви про надійний повний агент.

## Що змінилось

- Three-tool evaluator driver використовує компактний English prompt v3, строгий final schema та щонайбільше одну спробу виправити final. Виправлення витрачає той самий бюджет. Native tool selection не обмежений JSON grammar; grammar застосовується лише до завершального turn.
- Модель бачить короткі локальні evidence IDs, обмежені буквальні spans та справжні locators. Заголовки без section/page/anchor виключено. Невідомі IDs і непідтверджені буквальні цитати відхиляються. Це не доводить істинність довільного переказу: семантичні помилки залишаються предметом deterministic gold scorer.
- Після слабкого пошуку або неповних dated siblings дозволена одна підказка про follow-up; саме модель обирає наступний виклик. Query не формується за benchmark keywords, gold не входить у runtime.
- Після підтвердженого запису або terminal tool error агент переходить до завершення. Справжній receipt відображається навіть при зіпсованому model final, але це не перетворює незавершену задачу на PASS. Невідомий write outcome повідомляється прямо, без нового operation ID.
- Summary зберігає короткий referent із запиту для займенників, як untrusted memory, а не доказ чи дозвіл.
- Completion audit тепер застосовується відразу до кожного outcome та підсумку. Кожний новий run містить snapshot коду, prompts і evaluator inputs з hashes. Це перевірка незакоміченого дерева, не committed submission revision.

## Перевірені команди

З кореня HW3 worktree, у вже наявному locked environment:

```powershell
.\hw3\.venv\Scripts\python.exe -m unittest discover -s hw3/tests -q
.\hw3\.venv\Scripts\python.exe -m unittest evals.hw3.tests.test_driver_iteration evals.hw3.tests.test_live_reporting -q
.\hw3\.venv\Scripts\python.exe -m evals.hw3.live_run --model qwen2.5:3b --context 8192 --repeats 2
```

Перші дві команди: **138 tests OK / 14.588 s** та **17 tests OK / 5.554 s**. Це offline policy/contract tests; частина відкриває справжній SDK stdio subprocess із тимчасовою SQLite. Вони не є behavioral model PASS. Full-suite підсумки, per-task usage та посилання на traces наведено в [актуальному REPORT](../../REPORT.md).

Додаткові read-only перевірки:

```powershell
.\hw3\.venv\Scripts\python.exe -m evals.hw3.evaluate coverage --output docs/hw3/evidence/iteration2_coverage_20261207.json
.\hw3\.venv\Scripts\python.exe -m evals.hw3.evaluate score --trace evals/hw3/tests/wrong_trace.json --output docs/hw3/evidence/iteration2_wrong_trace_check_20261207.json
```

Coverage exit 0: 22 guide rows / 29 variants, не behavioral виконання. Навмисно хибний fixture trace дав очікуваний **exit 1 / passed=false**: `atomic_receipt_and_commit_count`, `committed_row_delta`, `row_requires_receipt`. Непідтверджений додатковий DB row не приховується текстом відповіді. [Coverage evidence](evidence/iteration2_coverage_20261207.json), [negative check](evidence/iteration2_wrong_trace_check_20261207.json), [offline checks](evidence/iteration2_checks_20261207.json).

[Preservation audit](evidence/iteration2_preservation_20261207.json): 194 historical run files збігаються з submission snapshot; corpus, overlay, tasks, notebooks, gold і всі три locks збігаються з початком ітерації. Bootstrap перевірив усі 20 inherited hashes. Журнал людських рішень не змінено.

## Встановлені моделі й експерименти

`qwen2.5:3b` лишається окремим локальним профілем. Context 8192 замість baseline 4096: порівняння не ізолює причинний вплив окремого code fix. Task budgets та gold не послаблювалися.

Оригінальна `qwen3:4b` у діагностиці перевищувала 180 s response deadline. Створено додатковий локальний alias `qwen3-hw3:4b` з тими самими weights, явним завершенням thinking prefix при `think=false` та batch 64. [Build evidence](evidence/iteration2_template_build_20261207.json), [digest/weight identity](evidence/iteration2_local_alias_20261207.json). Це не нові weights і не підтверджено успішний full-suite profile: діагностичні повтори alias теж перевищували deadline. Soft `/no_think` також не усунув спостереженого timeout. Оригінальні model tags не перезаписувались.

Офіційні підстави для експерименту: [Ollama create](https://docs.ollama.com/api/create), [template variables](https://github.com/ollama/ollama/blob/main/template/template.go), [Qwen3 model card та /no_think](https://huggingface.co/Qwen/Qwen3-4B). Ollama сам об'єднує system messages; defensive merge у adapter не слід називати доведеною причиною попередніх failures. Малий nonce probe підтвердив видимість system instruction. GPU spill як причина повільності — гіпотеза, не ізольований вимір.

Проміжна feedback v3 містила помилку форматування literal `filters={}`; фактичні невдалі runs збережено. У v4 braces escaped і додано regression test. Історичні v1–v3 не видалено. Усі діагностичні runs, включно з перерваними, залишено в `evals/hw3/runs/`; вони не зараховуються до повного denominator. Usage незавершених calls невідоме.

Paid calls не було. Local API charges $0; hardware costs невідомі. Журнал людських рішень та прийняті користувачем формулювання REFLECTION не змінювались.

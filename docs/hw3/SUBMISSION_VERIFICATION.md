# Перевірка submission candidate — 2026-12-07

Гілка `hw3-agent-system`, HEAD `ae1a3b55bdb37dd60694add67cc3e767e3f62ac3`.
HW3 зміни ще не закомічені. Це перевірка working tree; push, PR і submission не виконувались.

## Фактичні виконання

Команди виконано з кореня HW3 worktree. Локальний uv 0.13.5 встановлено в ignored
`hw3/runtime/uv-tool`, його `bin` тимчасово додано до PATH. Це не зміна locks або
залежностей проєкту. Python 3.12.15 і Ollama 0.40.13 вже були встановлені.

| Команда | Спостережений результат |
|---|---|
| `hw3/.venv/Scripts/python.exe -m unittest discover -s hw3/tests -v` | 128 tests, OK, 14.719 s; без model calls, із реальними MCP subprocess tests |
| `uv run --project hw3 --locked python -m hw3 demo --output docs/hw3/evidence/submission_demo_first_20261207.json` | Exit 0, реальний stdio read + local native search; retrieval roundtrip 74.469 s |
| `uv run --project hw3 --locked python -m hw3 demo` | Exit 0, реальний stdio read + local native search; retrieval roundtrip 72.016 s; UTF-8 console output виправлено |

Обидва demo використали `qwen3:4b`, digest
`359d7dd4bcdab3d86b87d73ac27966f4dbb9f5efdfcc75d34a8764a09474fae7`.
Обидва зберегли фактичну відповідь «Квадратний знак у лідері Нелл Вей означає вантаж»
з `chunk_c347c9b872119b746e2e133b`. Locator:
`data/hw2/html/redwater-nell-vey.html#second-bell-crossing`, version `1.0`.
Passage говорить: “The square beside the ledger entry means freight; a circle marks a passenger.”
Факт підтримано, але «у лідері» — мовна помилка. Це constrained integration demo,
не доказ автономної якості повного task set. Діапазон двох retrieval roundtrips:
72.016–74.469 s. API charges $0; hardware cost не виміряно.

- [Перше виконання, незмінене](evidence/submission_demo_first_20261207.json).
- [Exact-command виконання, копія незмінених bytes](evidence/submission_demo_exact_20261207.json).
  Початковий ignored output: `hw3/runtime/demo/b3390500e92140da81994a20eae156fc.json`.
- [Перевірка 108 локальних посилань](evidence/submission_links_20261207.json):
  README, REFLECTION, checklist; перевірено файли, heading anchors та explicit HTML IDs.

## Ізоляція й межа revision

Створено disposable clone в ignored `hw3/runtime/submission-check-20261207/checkout`:

```powershell
git clone --shared --no-checkout . hw3/runtime/submission-check-20261207/checkout
# У корені цього clone:
git checkout --detach ae1a3b55bdb37dd60694add67cc3e767e3f62ac3
git status --porcelain
```

Exit 0, status порожній; на цьому commit немає HW3. Git показав успадковане warning
щодо `.gitattributes`; файл не змінювали. Потім перенесено 377 явних candidate files
з `git ls-files --cached --others --exclude-standard`, без `.env`, `.venv`, runtime,
weights і готових indexes. Це **uncommitted candidate overlay**, не clean HW3 commit.
[Початковий manifest перенесених bytes](evidence/submission_candidate_manifest_20261207.json)
не є фінальним submission manifest: подальші документаційні зміни фіксуються окремо.

У clone реально виконано `uv sync --project hw3 --locked` і
`uv sync --project hw2 --locked`: обидві команди exit 0, створено окремі нові `.venv`.
Повторно використано вже встановлений Python; packages завантажувалися.
Це не перевірка інсталяції Python/Ollama на чистій ОС.

У новому isolated environment також виконано:

```powershell
uv run --project hw3 --locked python -m unittest discover -s hw3/tests
uv run --project hw3 --locked python -m unittest evals.hw3.tests.test_live_reporting -v
```

128 tests OK за 14.223 s; 9 reporting tests OK за 0.001 s. Моделі ці тести не викликали.
Усі файли реалізації збігалися з candidate manifest; після snapshot змінювалися
лише README/checklist та додавалися нові submission evidence/documents.

### Cold download і окрема перевірка з кешем

Перша команда `uv run --project hw2 --locked python -m evals.hw2.ci prepare`
у clone отримала 30 public PDFs і tokenizer. Завантаження E5 ONNX із Hugging Face
залишало temporary file 0 bytes понад три хвилини. Процес підготовки зупинено вручну
після приблизно 7,5 хв загалом; exit 1 після зупинки. Це **не природний timeout/error
від HW2** і не доведена постійна недоступність URL. Cold preparation лишається unverified.

Для окремої warm-cache перевірки скопійовано тільки три вже наявні реальні pinned
assets: E5 ONNX, reranker ONNX та reranker tokenizer. SHA-256 source і copy перевірено
за constants HW2; оригінали не змінено. [Точні paths і hashes](evidence/submission_model_cache_20261207.json).
Готовий index не копіювали, `.venv` не переносили. Це не fixtures і не підміна retrieval;
повторний `prepare` має побудувати новий справжній index.

Повторний `uv run --project hw2 --locked python -m evals.hw2.ci prepare` завершився
exit 0. [Оригінальний prepared receipt](evidence/submission_isolated_prepared_20261207.json)
фіксує index `9bc57fcd186681ed38f61639c66d63e7a501c67451606c77860560c8ac000ff4`,
той самий fingerprint, що у робочому HW2. Поле `profile` цього HW2 receipt описує
історичний HW2 eval profile; prepare не запускав qwen2.5 або іншу генерацію.

Після цього **точна команда** `uv run --project hw3 --locked python -m hw3 demo`
у корені isolated candidate завершилася exit 0: actual SDK stdio read, native HW2
search, відповідь про вантаж із тим самим перевіреним anchor. Retrieval roundtrip
71.453 s. [Незмінений isolated demo output](evidence/submission_demo_isolated_20261207.json).
Усі три фактичні demo: 3/3 protocol/citation-membership PASS, 0 agent writes,
діапазон 71.453–74.469 s. Мовну помилку «у лідері» відтворено в усіх трьох;
це не результат повного task set. Model tag/digest той самий, що вище.
Це перевірка нових environments і нового index з кешованими моделями, не clean OS
і не committed HW3 revision.

Для повторення стандартного setup на машині з робочим download:

```powershell
uv sync --project hw2 --locked
uv sync --project hw3 --locked
uv run --project hw2 --locked python -m evals.hw2.ci prepare
uv run --project hw3 --locked python -m hw3 demo
```

## Невиконані людські перевірки

Після вашого file review і створення submission commit треба повторити locked setup,
demo та link audit саме на його SHA. Live course rubric недоступний цьому середовищу;
поточні критерії/дедлайн звіряються вручну. Доповнення після перевірок: 2026-12-07
Roman погодив формулювання REFLECTION і підтвердив відсутність особистої технічної
перевірки епізодів 3–5. Історичні evidence/manifest залишено незмінними; їхні hashes
описують попередню редакцію документації.
Новий інтерактивний APPROVE/CANCEL walkthrough потребує особистого terminal review;
автоматичні policy/process tests не підміняють вашу дію.

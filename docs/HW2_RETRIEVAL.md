# HW2 · локальний пошук

## Відтворення

Команди виконуються з кореня репозиторію після ingestion. Побудова використовує зафіксовані байти manifest.jsonl і chunks.jsonl.

```powershell
uv sync --project hw2 --locked
uv run --project hw2 --locked python -m hw2.retrieval build --fetch-model
uv run --project hw2 --locked python -m hw2.retrieval query "Nell Vey" --mode dense
uv run --project hw2 --locked python -m hw2.retrieval query "Nell Vey" --mode hybrid --source-type html
uv run --project hw2 --locked python -m hw2.check_retrieval
```

Прапорець --fetch-model дозволяє перше завантаження ваг. Наступні запуски працюють із локальними файлами. Пропущені або змінені ваги викликають помилку. Для журналу запиту додайте --output results/hw2/NEW_NAME.json. Наявний журнал захищено від перезапису.

## Модель та індекси

Використано intfloat/multilingual-e5-small, ревізію 614241f622f53c4eeff9890bdc4f31cfecc418b3, офіційний файл onnx/model_qint8_avx512_vnni.onnx. Це int8-варіант моделі. Його SHA-256 зафіксовано в hw2/retrieval.py. ONNX Runtime використовує CPUExecutionProvider, чотири потоки, masked mean pooling і L2-нормалізацію. Розмір вектора — 384. Інструкція автора задає префікси та спосіб pooling. [Модель](https://huggingface.co/intfloat/multilingual-e5-small/tree/614241f622f53c4eeff9890bdc4f31cfecc418b3).

Кожен текст має буквальний префікс passage: і пробіл, кожен запит — query: і пробіл. Перевірка довжини включає префікс і спеціальні токени. Ліміт 512 перевіряється перед inference, автоматичне обрізання вимкнено.

Ваги зберігаються в data/hw2/models/, покоління індексів — у data/hw2/indexes/. Обидва каталоги ігнорує Git. Нове покоління спочатку повністю будується в тимчасовому каталозі, потім публікується перейменуванням. Fingerprint охоплює модель, обидва корпусні файли, tokenizer lock, код retrieval, HW2 lock та версії бібліотек. ready.json містить fingerprint, кількість точок, конфігурацію і SHA-256 лексичного індексу. Зміна будь-якого входу вимагає окремого покоління.

Qdrant local зберігає cosine-вектори й метадані кожного чанка. bm25.json зберігає частоти термів та документи. BM25 використовує k1=1.5, b=0.75 і додатний IDF log(1+(N-df+0.5)/(df+0.5)). Статистика IDF і середня довжина обчислюються на повному індексі. Токенізація застосовує NFC та casefold, зберігає Unicode-літери, діакритику, цифри й внутрішні апострофи/дефіси.

## Фільтри, версії та ранжування

Параметри --document-id, --adventure-group, --source-type і --version комбінуються через AND та точний збіг. Scope обчислюється до candidate top-k і передається обом гілкам. Порожня множина повертає порожній результат. BM25 повертає лише чанки з додатним лексичним score.

Різні document_id в одній adventure_group залишаються окремими творами. Для одного document_id кілька пар version/raw_sha256 в обраному scope викликають помилку з вимогою точного version. Якщо одна версія має різні raw_sha256, потрібне виправлення корпусу. Дата або число у назві файла не визначає редакцію автоматично. Прапорець --version має буквальну семантику, тому 1.0 і 1.00 відрізняються.

RRF обчислює суму 1/(60+rank) для присутніх гілок. За замовчуванням кожна гілка дає до 20 кандидатів, фінальний top-k — 5. Dense_only повертає cosine-порядок, hybrid — RRF-порядок. Для стабільного порядку ties score округлюється до десяти десяткових знаків, другий ключ — chunk_id. Локальний dense запит оцінює весь дозволений scope перед відсіканням кандидатів, що забезпечує стабільність на межі top-k для цього невеликого корпусу.

Журнал містить index_id, query, filters, eligible_chunks, candidate_limit, впорядковані dense_candidates та bm25_candidates, fusion з рангами обох гілок і результатами RRF. Повернені чанки містять document_id, locator, title, sections/anchor, pages, version, raw_sha256 та offsets. Ілюстративні запити перевіряють роботу механізму. Для вимірювання якості потрібен наступний етап із розміченими питаннями.

## CrossEncoder та development-питання

Режим hybrid_rerank бере перші 20 чанків після RRF у тому самому scope. CrossEncoder спільно кодує пару question/passage і повертає logit релевантності кожної пари. Ці logits визначають новий порядок, з якого повертаються top 5. Chunk ID, фільтри й вихідні тексти зберігаються. Журнал містить hybrid_pool_ids, before_rank, after_rank, score та відбиток reranker-коду й моделі. Префікси E5 застосовуються лише до dense-етапу.

Зафіксовано cross-encoder/mmarco-mMiniLMv2-L12-H384-v1, ревізію 1427fd652930e4ba29e8149678df786c240d8825, офіційний int8 ONNX-файл. Ваги й окремий tokenizer перевіряються за SHA-256. CPUExecutionProvider використовує чотири потоки. Пара з query, passage та спеціальними токенами має вкладатися в 512 токенів. Перевищення викликає помилку. [Ревізія моделі](https://huggingface.co/cross-encoder/mmarco-mMiniLMv2-L12-H384-v1/tree/1427fd652930e4ba29e8149678df786c240d8825).

```powershell
uv run --project hw2 --locked python -m hw2.reranker --fetch
uv run --project hw2 --locked python -m hw2.retrieval build
uv run --project hw2 --locked python -m hw2.retrieval query "Nell Vey" --mode hybrid_rerank --document-id dm_redwater_nell_vey
uv run --project hw2 --locked python -m hw2.retrieval_review validate
uv run --project hw2 --locked python -m hw2.check_reranker
```

Чинні режими — dense_only, hybrid, hybrid_rerank. Старе ім’я dense підтримується як alias. Зміна retrieval-коду створює новий fingerprint індексу, а попереднє покоління залишається доступним на диску.

У evals/hw2/retrieval/ зафіксовано 12 українських development-питань, 8 із точним document_id/version і 4 каталогові. Для запиту про названу пригоду caller має передати document_id. Adventure_group обирається лише для навмисного пошуку по пов’язаних документах. Цей контракт перевіряється на метаданих двох епізодів однієї групи. Автоматичне визначення епізоду з довільного тексту потребує окремого шару застосунку.

Еталони створено за фрагментами джерел до пошукового запуску. 19 груп доказів описують необхідні факти, а alternative_chunk_ids усередині кожної групи — взаємозамінні носії одного факту. Для цих конкретних фрагментів кожна група має один придатний чанк. Сім питань потребують кількох груп доказів. Близькі відволікальні фрагменти зафіксовано окремо. Один чанк може одночасно містити правильний і відволікальний факт.

protocol.json фіксує хеші чанків, маніфесту, питань, пропозицій, reranker-коду, fingerprint індексу, candidate pool 20, k=5 і правило ties. Усі три режими використовують однакові питання та scope. Набір має split=development і зберігається окремо від майбутнього held-out answer test set.

Для ручного перегляду відкрийте [WORKSHEET.md](../evals/hw2/retrieval/WORKSHEET.md). Звірте кожну цитату з вказаною сторінкою PDF або HTML anchor. У reviews.json заповніть status, reviewer, reviewed_on і за потреби notes. Статус approved означає підтвердження всіх необхідних фактів, scope та альтернативних чанків конкретного питання. Помилковий еталон позначте rejected із поясненням. Початковий статус усіх питань — pending.

```powershell
uv run --project hw2 --locked python -m hw2.retrieval_review validate --require-approved
```

Звичайна валідація перевіряє структуру, хеші оригіналів, точні evidence offsets і відповідність chunk ID. Варіант --require-approved додатково вимагає 12 підтверджень із reviewer і датою. Після зміни еталона його label_sha256 потребує нового перегляду.


## Version policy · 29.11.2026

Новий корпус і стратегія: `results/hw2/corpus_v2_20261129/selected_strategy.json`. Той самий hybrid_rerank, pool=20, k=5; попередні development metrics не є вимірюванням нового корпусу. Manifest lookup використовує (document_id, version, raw_sha256).

Усі metadata filters застосовуються до обох гілок перед top-k. Явна version має пріоритет. Без version для одного document_id з кількома редакціями потрібні рівно одна current і явні взаємні supersedes/superseded_by з іншою superseded редакцією; інакше помилка неоднозначності. Не використовуються порядок назв файлів або числове сортування версій. Складні ланцюги без однозначного взаємного зв’язку відхиляються. Невідомий scope повертає порожній набір, без розширення. Старі версії залишаються доступними за явним scope.

`version_checks.json` містить 13 реальних локальних retrieval перевірок і детермінований повтор. Запит — загальний технічний probe, не held-out питання; answer generation не запускали. Старий корпус/код збережено у `data/hw2/corpus_snapshots/pre_lantern_20261129/`.

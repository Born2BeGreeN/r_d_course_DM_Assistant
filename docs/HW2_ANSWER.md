# HW2 · локальна відповідь (26.11.2026)

Команда з кореня: `uv run --project hw2 --locked python -m hw2 demo`.
Використано обрану на development-наборі стратегію hybrid_rerank: 20 кандидатів, top-5, ті самі чанки, моделі, фільтри та порядок ties. Виклик AdventureCard/Pipeline відсутній. Gold, predictions та retrieval-еталони не входять у prompt.

## Налаштування PowerShell

Якщо uv не в PATH, у цьому checkout є локальний виконуваний файл:

```powershell
$env:Path = "$PWD\.tools\bin;$env:Path"
$env:UV_CACHE_DIR = "$PWD\.uv-cache"
$env:UV_PYTHON_INSTALL_DIR = "$PWD\.tools\python"
$env:PYTHONIOENCODING = 'utf-8'
uv sync --project hw2 --locked
```

На новій машині спочатку встановіть uv, Python 3.12 і Ollama. Для першої підготовки корпусу та моделей (потрібна мережа; платних API немає):

```powershell
uv run --project hw2 --locked python -m hw2.sources --fetch --require-gate
uv run --project hw2 --locked python -m hw2.ingest --fetch-tokenizer --verify
uv run --project hw2 --locked python -m hw2.retrieval build --fetch-model
uv run --project hw2 --locked python -m hw2.reranker --fetch
ollama pull qwen3:4b-instruct-2507-q4_K_M
ollama create qwen3-hw4-instruct:4b -f prompts/hw4/ollama/qwen3_instruct_nothink_v1.Modelfile
```

Ollama має працювати на localhost:11434 (за потреби `ollama serve` в окремому терміналі). Поточний профіль використовує `qwen3-hw4-instruct:4b` з digest `6eff52c679b27994bd99695fa11a2b52f0c49d24fc6953e790447fde6b9f1109`, Q4_K_M. Змінений digest блокується: новий артефакт потребує окремої перевірки. Індекс, ваги й tokenizer binaries ігноруються Git. Demo сам будує відсутній індекс із заморожених чанків, або завантажує готовий; відсутні ваги дають явну помилку з інструкцією. Setup не перезаписує історичний ingestion: `--verify` звіряє його.

```powershell
uv run --project hw2 --locked python -m hw2 demo
uv run --project hw2 --locked python -m hw2 question "Що означає квадратна позначка в журналі Nell Vey?" --document-id dm_redwater_nell_vey --version 1.0
uv run --project hw2 --locked python -m unittest discover -s evals/hw2/answer -v
uv run --project hw2 --locked python -m evals.hw2.answer.smoke
```

`question` також підтримує `--adventure-group`, `--source-type`. Фільтри — точне AND до формування кандидатів. Для конкретного епізоду передавайте document_id; group ширший і не замінює document_id. Без фільтрів це пошук у всьому каталозі. Невідомий scope не розширюється. Конфлікт версій блокується.

## Контекст, твердження та межі перевірки

Окрема схема RAGResponse: answered/insufficient_evidence та максимум три атомарні claims. Остаточний пілот answer_v4/verify_v3 видає фактичні твердження дослівною мовою джерела з українським оформленням. Код виводить text безпосередньо з supporting_span, а span — існувати в конкретному переданому чанку. Це свідоме обмеження після помилки українського переказу v2. Назва, розділ, сторінки PDF/anchor HTML, версія й locator беруться кодом зі збережених метаданих. Невідомі, непередані та позаскопові ID, відсутні цитати й довільні перекази відхиляються.

Другий локальний виклик перевіряє змістову підтримку, відповідність запитанню, атомарність та написання імен. Усі оцінки мають бути true, кількість оцінок має збігатися. ID/substring не вважаються доказом entailment. Негативний verdict вилучає відповідне твердження; якщо підтверджених тверджень немає, повертається відмова. Часткова відповідь не означає повноти щодо всіх частин запитання. Суддя qwen2.5:3b залишається помилковим, некаліброваним; це не гарантія семантичної правильності. Поріг retrieval/abstention не вигадано. Порожній контекст не викликає модель. Інструкції всередині документів позначено як недовірені дані.

Вікно 8192; максимум 768 вихідних токенів на кожен із максимум двох викликів. Консервативна верхня межа — кількість UTF-8 байтів для byte-level BPE Qwen, плюс 512 токенів для chat framing. Окремо враховано system, question, serialized evidence, JSON schema та output. Evidence cap 2000 застосовано до цієї верхньої межі, включно з метаданими, тому реальний контекст суттєво менший за 2000 токенів. Це обережний старт, не оптимізований recall пакувальника. Величезний question або verifier prompt відхиляються до виклику. Фактичні prompt_eval_count перевіряються проти bound і вікна. Ліміт виходу й ознаки truncation перевіряє HW1 OllamaProvider.

Передаються лише цілі чанки з top-5. Точні дублікати та вже покриті source offsets пропускаються; часткові перетини з новими фактами залишаються. Пакувальник не знає gold і не гарантує збереження всіх потрібних фактів у малому бюджеті: included IDs, skips і proposed overflow bounds записуються. Генератор бачить тільки packed_context; суддя — лише цитовану підмножину цього контексту. Повні user payload, schema, prompt hash, usage, runtime та retrieval trace записуються в новий JSON, історичні файли не перезаписуються.

## Відтворення checkpoint

Залежності openai і python-dotenv потрібні для імпорту існуючого HW1 OllamaProvider/ModelResponse; OpenAIProvider не створюється. Платного профілю в цьому кроці немає. Кореневі залежності й HW1 код не змінено.

Додавання залежностей змінило HW2 lock і створило індекс `a0be0588c59c08cd98d153d2bb4b4271dd7f723f5b38f7d88792b8c5130fd85d`. Попередній `09b12e0d...` і результати checkpoint збережено. Старий lock скопійовано в `evals/hw2/retrieval/checkpoint_uv.lock`. Перед запуском перевіряється, що заміна лише hash lock на архівний відновлює точний старий fingerprint; зміни моделей, retrieval-коду, корпусу чи версій retrieval-бібліотек блокують запуск. У журналі є обидва index IDs і початковий strategy_id. Старий checkpoint validator закономірно не приймає новий runtime; історичні результати не видаються за повторно виміряні. Для replay старого checkpoint потрібне окреме середовище зі старим lock і початковим pyproject (без двох доданих залежностей), не заміна файлів поточного checkout.

## Виконані команди цього кроку

Фактично виконано перевірки `git status --short`, `git branch --show-current`, `git rev-parse HEAD`, `git diff --stat d0b6c2e -- src main.py pyproject.toml uv.lock`, читання AGENTS/кодів/метаданих, локальні probes Ollama та import checks. Для залежностей: `uv add --project hw2 python-dotenv 'openai>=3.42.0'` через `.tools/bin/uv.exe`. Виконано CLI help, unittest discover, кілька реальних demo та `python -m evals.hw2.answer.smoke`. Невдалі спроби збережено, див. prompt CHANGELOG. Кореневий lock не змінено, push/commit і платних викликів не було.

Наступний крок користувача: запустити demo наведеною командою, переглянути цитату та результати, далі окремо підготувати held-out answer-набір і ручну калібровку судді. Цей крок не заявляє фінальної якості RAG і не додає фальшивих human approvals.

## Виміряні фінальні smoke · answer_v4/verify_v3

[Машинний підсумок і SHA-256 журналів](../results/hw2/answers/summary.json).

| Приклад | Рішення | Реальні input/output tokens |
|---|---|---|
| Значення квадрата в журналі Nell Vey | answered, дві окремі цитовані пропозиції | генератор 749/58; суддя 517/136 |
| Дата народження Nell Vey | insufficient_evidence | 728/12 |
| Те саме питання про квадрат, scope іншої HTML-пригоди | insufficient_evidence | 624/12 |

Для demo включено 3 чанки, 2 пропущено через evidence cap; консервативні input bounds 4113 та 3261 плюс резерв 768 вкладаються у 8192. Генерація тривала 2.86 с, перевірка 7.94 с (не повна latency CLI). 12 офлайн-тестів пройшли. Додатково звірено span/citation round-trip, IDs у packed context, актуальні code/lock hashes і фактичне usage всіх трьох фінальних журналів. git diff --check пройшов. Історичні проміжні спроби залишено, зокрема false acceptance v2. Навіть за temperature=0 результати судді між локальними запусками відрізнялися; повторювана конфігурація не означає побітову детермінованість генерації.

Змінені/додані файли цього кроку наведено в [HW2_ANSWER_FILES.txt](HW2_ANSWER_FILES.txt). Це список для перегляду, не автоматичне staging чужої незакоміченої роботи.

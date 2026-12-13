# HW4 — API Adventure Assistant

Для контейнерного запуску використовуйте кореневий `compose.yaml`. [Підготовка Ollama, ключів і публічних моделей пошуку, запуск та перевірка](DEPLOYMENT.md)

HTTP-шлях використовує той самий `hw3.runtime_agent.AgentRuntime.answer`.
Новий Python 3.12 project має власний lock із FastAPI, HTTPX та MCP; HW1/HW2/HW3
locks не змінені. Сервіс підтримує JSON, SSE, публічний пошук і підтвердження запису в кампанії.

Оператор може переглянути чотири групи метрик і локальну скриньку чергового. Команди, значення лічильників і порядок дій під час збою наведено в [операторській інструкції](OPERATIONS.md).

Час до видимого тексту в SSE, затримки під навантаженням і витрати виміряно клієнтом на реальному локальному Qwen. [Таблиці, трасування та команди повтору](../REPORT.md#hw4--клієнтський-бенчмарк-локального-api)

Експеримент step 9 перевірив коротшу підказку з прикладом JSON після публічного пошуку. На 60 теплих запитах середня затримка зросла з 56,993 до 59,649 с, а кількість помилок з 2 до 8. Приймання — **BLOCKED**, серверний прапорець `HW4_PUBLIC_FINAL_FORMAT_HINT` вимкнено за замовчуванням. [Таблиця OFF/ON та причини](../REPORT.md#парне-вимірювання-off--on-за-замороженим-розкладом-step-8) · [Послідовність відтворення](../evals/hw4/step9/README.md)

## Приватність та інструкції в даних

Шлюз обробляє поширені email, українські телефони з міжнародним кодом `+380` та десятизначні ідентифікатори з міткою ІПН, РНОКПП, IPN або RNOKPP. Для телефону допускаються пробіли, дужки, крапки й дефіси. Контекст податкового номера може бути назвою поля у вкладеному JSON. Десятизначний номер карти пригоди без податкової мітки зберігається. Та сама функція обробляє вкладені аргументи, серіалізований JSON, історію й текст, який модель одержує повторно після невдалої відповіді.

| Межа | Рішення |
|---|---|
| Вхідні JSON і SSE | До пошуку в кеші та запису в пам’ять перевіряється запит користувача. Правила виявляють визначені спроби перевизначити інструкції, отримати службові дані чи видати текст за людське підтвердження, а також інертний тестовий маркер. Публічна команда запису отримує відмову. |
| Пошук і пам’ять | Запит до енкодера та повні фрагменти для ранжувальника проходять проєкцію приватності. Діє окрема перевірка знайденого тексту, включно з нотатками та історичним синтетичним handout. Вибір забороненого фрагмента завершує хід із `untrusted_retrieval` до наступного виклику моделі або пропозиції запису. |
| Модель і вихід | `BudgetedModel.achat` резервує бюджет і передає масковану копію повідомлень, схеми та інструментів. Відповідь та метадані провайдера перевіряються до використання агентом. JSON, завершення SSE і результат воркера проходять спільну перевірку. Перший токен провайдера дає сигнал часу. Клієнт бачить текст після перевірки цілого результату. |
| Redis і журнали | Воркер приймає тільки два дозволені ID документів. Чутливі запити обходять спільний кеш. Під час роботи API журнали транспорту мають фіксовані повідомлення, журнал доступу Uvicorn вимкнено. При помилці сервер повертає дозволений код і `X-Trace-ID`. Наповнення документів, заголовки ключа та локальні змінні винятків не експортуються. |

Публічний режим і воркер не відкривають приватний каталог або нотатник. У кампанії модель може запропонувати нотатку. Людина окремим запитом подає операцію, токен попереднього перегляду, сесію, кампанію й точний вміст. Сервер звіряє власника та строк дії й передає підписаний дозвіл до справжнього MCP-процесу. Точний повтор використовує наявну квитанцію. [Оцінка трьох складових ризику для цього розгортання](../README.md#hw4--приватність-і-межі-довіри-api).

Команди з кореня worktree використовують синтетичні приклади та керовану модель. Друга команда перевіряє запис у тимчасовому SQLite через справжній локальний MCP.

```powershell
.\hw4\.venv\Scripts\python.exe -m hw4.tests.test_privacy_gateway -v
.\hw4\.venv\Scripts\python.exe -m evals.hw4.approval_traces
.\hw4\.venv\Scripts\python.exe -m unittest hw4.tests.test_privacy_model hw4.tests.test_retrieval_guard -v
```

## Шлях виконання

Усі три маршрути чату після автентифікації викликають успадкований
`AgentRuntime.answer`. Версія v1 використовує `Sessions.answer_v1`,
сумісний `POST /chat` використовує `Sessions.answer`. Виклик моделі йде через
`HttpRuntime.model_call`
→ `hw3.model_call.call_model` → `BudgetedModel.achat` → `OllamaModel.achat` → `AsyncOllama.chat/request`
→ **`await httpx.AsyncClient.stream` / `async for response.aiter_bytes()`**.

Один client/pool створюється FastAPI lifespan і закривається один раз навіть при
помилці startup. Provider HTTP не використовує thread, urllib чи subprocess.
Старий CLI/eval використовує legacy sync adapter через окрему гілку seam.
Schema, model/options і повідомлення формуються для конкретного виклику;
async adapter не має mutable `response_schema`. Native tool calls та їх ID,
`done_reason`, token counts і provider durations зберігаються. Для v1 транспорт
надсилає Ollama `stream:true`, читає NDJSON поступово й збирає повідомлення для
перевірки агентом. Сумісний `/chat` отримує відповідь Ollama одним JSON.
Шлюз зберігає категорію транспортної помилки та виміряний час до обробки винятку планувальником HW3. Upstream timeout або підтверджений 5xx дає 503 з `Retry-After`, upstream 429 дає 429, а локальний дедлайн дає 504. Відкритий SSE передає причину в термінальній події. [Повний контракт деградації](OPERATIONS.md#деградація-та-сповіщення)

## Стан і ресурси

Для `v1` сервер визначає principal і дозволені кампанії з мапи ключів та перевіряє
власника сесії. У режимі `public_lookup` кожен запит отримує чистий контекст
і доступ до публічного пошуку. Режим `campaign` використовує стан у межах
`(principal, campaign, session_id)`. Незалежні сесії працюють паралельно,
а запити однієї сесії виконуються послідовно.
За замовчуванням: 64 entries та admitted turns, idle TTL 900 с, максимум 100
turns перед очищенням; sweeper раз на максимум 30 с. Memory має старі HW3 bounds.
Events/responses/envelopes не накопичуються між turns. Активний entry не видаляється.
SQLite тут тимчасова й окрема для кожної сесії кампанії та очищується при
expiry/shutdown. У v1 агент може підготувати чернетку нотатки. Запис виконує
окремий маршрут після підтвердження людиною. Публічний режим і сумісний
`/chat` не мають права записувати нотатки.

Пошук: один `SearchOwner`, один executor thread, одна `SearchAdventure` та її
старий HW2 child process — єдиний власник embedded Qdrant. Максимум 8 queued +
running jobs. Після cancel/timeout waiter від'єднується, але slot зайнятий до
реального завершення worker; чужий пошук не abort-иться. Прострочені queued jobs
не викликають index. Власний timeout активного worker завершує і reap-ить child
перед наступним запуском. Overlay result обчислюється локально для campaign;
скасований job не змінює runtime/ledger іншої або наступної відповіді.
SQLite initialization/read/cleanup виконуються у bounded blocking pool.
MCP залишається через `hw3/.venv`, HW2 worker — через `hw2/.venv`; Windows/Linux
шляхи вибираються старим кодом. У deployment потрібні обидва environments і assets.

**Підтримується один API process (`--workers 1`) на один embedded index.**
Міжпроцесну координацію Qdrant/сесій цей крок не додає.

## Локальний запуск

З кореня worktree `C:/PROJECTS/r_d_course_DM_assistant/.worktrees/hw4-production-api`:

```powershell
uv sync --project hw4 --locked
uv sync --project hw3 --locked
uv sync --project hw2 --locked
docker compose -f hw4/compose.redis.yml up -d --wait redis
$env:HW4_REDIS_URL = 'redis://127.0.0.1:6379/0'
# Чинний локальний ключ можна завантажити за інструкцією нижче.
# Для приватної демонстрації встановіть також окремий HW4_HUMAN_API_KEY.
if ([string]::IsNullOrWhiteSpace($env:HW4_LOCAL_API_KEY)) { throw 'Set HW4_LOCAL_API_KEY first' }
$grants = @{}
$grants[$env:HW4_LOCAL_API_KEY] = @{ principal='public-demo'; campaigns=@(); can_confirm=$false }
if ($env:HW4_HUMAN_API_KEY) {
    if ($env:HW4_HUMAN_API_KEY -eq $env:HW4_LOCAL_API_KEY) { throw 'Use two different keys' }
    $grants[$env:HW4_HUMAN_API_KEY] = @{ principal='local-dm'; campaigns=@('A'); can_confirm=$true }
}
if ($env:HW4_OPERATOR_API_KEY) {
    if ($grants.ContainsKey($env:HW4_OPERATOR_API_KEY)) { throw 'Use a separate operator credential' }
    $grants[$env:HW4_OPERATOR_API_KEY] = @{ principal='local-ops'; campaigns=@(); can_observe=$true }
}
$env:HW4_API_KEYS_JSON = $grants | ConvertTo-Json -Depth 4 -Compress
$env:HW4_OLLAMA_BASE_URL = 'http://127.0.0.1:11434'
$env:HW4_OLLAMA_MODEL = 'qwen3-hw4-instruct:4b'
$env:HW4_OLLAMA_CONTEXT = '4096'
.\hw4\.venv\Scripts\python.exe -m uvicorn hw4.api:create_app --factory --workers 1 --no-access-log --host 127.0.0.1 --port 8000
```

У контейнері default URL — `http://host.docker.internal:11434`; для Linux Docker
потрібен host-gateway mapping або серверний URL `http://ollama:11434` у спільній
мережі. URL задається лише сервером. Redirects та environment proxies вимкнені;
startup `/api/tags` перевіряє встановлену локальну модель й відмовляється від remote model.
Реальну досяжність Ollama з контейнера в цьому офлайн-кроці не перевіряли.

Кожен ключ має містити принаймні 16 символів. Старий запис сервера
`{principal:'local-dm', campaign:'A'}` дає доступ до кампанії A без права
людського підтвердження. Provider URL, actor ID, права та signing key задає сервер.
Вимкніть debug-логування HTTP payloads і заголовків з ключами.

## Ключ для поточного локального API

Чинний ключ налаштований у серверному `HW4_API_KEYS_JSON`. Нове вікно
PowerShell не успадковує середовище вже запущеного сервера.
Для локального API 2026-12-09 підготовлено зашифровану копію того самого ключа:
`hw4/runtime/local-api-key.dpapi`. Файл виключено з Git. Використовується
[Windows DPAPI](https://learn.microsoft.com/en-us/powershell/module/microsoft.powershell.security/convertfrom-securestring?view=powershell-5.1)
під тим самим обліковим записом Windows; значення ключа в документації немає.

З кореня цього worktree виконайте в тому PowerShell, звідки надсилатимете запит:

```powershell
$hw4SecureKey = Get-Content -LiteralPath 'hw4/runtime/local-api-key.dpapi' -Raw -Encoding UTF8 | ConvertTo-SecureString
$env:HW4_LOCAL_API_KEY = [System.Net.NetworkCredential]::new('', $hw4SecureKey).Password
$hw4SecureKey.Dispose()
```

Команди завантажують ключ у поточний процес PowerShell без його друку.
Після цього можна виконати `POST /v1/ask` з прикладу нижче.
[Перевірка імпорту й авторизації](../evals/hw4/LOCAL_API_KEY_ACCESS_20261209.json)
пройшла без inference; серверні credentials не змінювалися.

## Публічна перевірка з PowerShell

`GET /healthz` повертає `{"status":"ok"}` після запуску сервісу.
Обидва запити до `/v1/ask` та `/v1/ask/stream` запускають локальну
генерацію. Виконайте у другому вікні PowerShell із завантаженим ключем.

```powershell
$api = 'http://127.0.0.1:8000'
curl.exe -sS "$api/healthz"
$body = @{ mode='public_lookup'; question='Where does Nell work?' } | ConvertTo-Json -Compress
$body | curl.exe -sS -H "X-API-Key: $env:HW4_LOCAL_API_KEY" -H 'Content-Type: application/json' --data-binary '@-' "$api/v1/ask"
$body | curl.exe -sS -N -H "X-API-Key: $env:HW4_LOCAL_API_KEY" -H 'Content-Type: application/json' --data-binary '@-' "$api/v1/ask/stream"
```

Для shell у Linux/macOS із тим самим ключем у змінній середовища:

```sh
api=http://127.0.0.1:8000
body='{"question":"Where does Nell work?","mode":"public_lookup"}'
curl -sS "$api/healthz"
curl -sS -H "X-API-Key: $HW4_LOCAL_API_KEY" -H 'Content-Type: application/json' --data-binary "$body" "$api/v1/ask"
curl -sS -N -H "X-API-Key: $HW4_LOCAL_API_KEY" -H 'Content-Type: application/json' --data-binary "$body" "$api/v1/ask/stream"
```

В обох випадках результат має поля `answer`, `status`, `sources`,
`response_id` і `trace_id`. Режим `public_lookup` приймає запит без
`campaign` і `session_id`. Якщо для фактичної відповіді бракує перевірених
джерел, сервер може повернути `abstain`.

Параметр `-N` вимикає буферизацію в curl. SSE віддає подію `progress`
зі стадією `accepted` при початку потоку, а `model_started` і `model_finished`
позначають виклики Ollama. `first_model_content_token` фіксується один раз,
коли сервер розібрав перший фрагмент Ollama з непорожнім `message.content`.
Час цієї події вимірює надходження тексту до сервера. Провайдер може
об’єднати кілька токенів в одному фрагменті. Фрагменти з самим `thinking`
або викликом інструмента не запускають цей таймер.

Сервер буферизує структуровану відповідь, доки не перевірить її формат,
джерела та безпечність вмісту. Перший текст відповіді передається у фінальній
події `result`. SSE-коментар `: first_answer_text_ms=...` у тому самому кадрі
та `elapsed_ms` у подіях прогресу рахуються від початку обробки потоку на сервері.
Клієнт може побачити текст пізніше через мережу або буфер проксі.
Після HTTP-заголовків помилки передаються термінальною подією `error`
з полями `error`, `http_status` та `trace_id`. HTTP-код відкритого потоку
залишається 200. При розриві з’єднання сервер скасовує роботу, тож клієнт
може не отримати термінальну подію.

## Обмеження Redis і публічний кеш

| Серверна змінна | Типове значення | Як діє |
|---|---:|---|
| `HW4_REQUEST_LIMIT` | 60 запитів | Спільний лічильник для `/v1/ask`, SSE, `/chat`, перегляду, підтвердження та скасування нотаток. |
| `HW4_WINDOW_SECONDS` | 60 с | Межі вікна кратні його довжині за годинником Redis. При 60 с нове вікно починається на початку кожної хвилини UTC. |
| `HW4_DAILY_TOKENS` | 100 000 токенів | Окремий бюджет для кожного ключа. Новий бюджет відкривається о **00:00 UTC**. |
| `HW4_CACHE_TTL` | 300 с | Строк від запису повної перевіреної відповіді. Читання не подовжує його. |

Сервер перевіряє `X-API-Key` до читання тіла запиту й передає Redis лише похідний ідентифікатор. Два ключі одного користувача мають окремі ліміти. Авторизовані невалідні запити, відповіді з кешу й кожне опитування `GET /v1/approvals` займають по одному запиту. Для перегляду чернетки достатньо звернутися до списку після `pending_approval`. Відкритий SSE-потік рахується один раз. При `429` дочекайтеся кількості секунд у заголовку `Retry-After`. Сервер обчислює її до кінця вікна або доби відповідно до коду помилки.

Кожна генерація проходить через `BudgetedModel.achat`, включно з виправленням формату й наступним викликом після пошуку. Перед відправленням сервер атомарно резервує всю місткість вхідного контексту Ollama плюс обмеження виходу. Для контексту 4096 і виходу до 1536 це **5632 токени на спробу**. Після відповіді залишається сума `prompt_eval_count + eval_count`. За відсутності одного з лічильників, таймауту чи розриву під час генерації повний резерв залишається в бюджеті початкової доби як невідоме використання. Якщо запит скасовано до відправлення моделі, відомі витрати дорівнюють нулю. Повторне завершення одного резерву не списує токени вдруге. Код воркера, який використовує модель шлюзу, має передати довірений `BudgetScope` власника роботи.

Кеш спільний для авторизованих читачів публічних джерел. До нього допускаються короткі фактологічні запитання українською чи англійською про предмет, згаданий у схваленому корпусі, наприклад `Where does Nell work?`. Решта запитів проходить звичайну обробку. Для запису потрібна остаточна відповідь зі статусом `answer`, перевіреними публічними посиланнями й успішним пошуком. Кампанійні сесії, персональні дані, дії, відмови, помилки й відновлення після помилок оминають кеш. Для SSE запис дозволено лише після успішного завершення передавання потоку.

Redis отримує SHA-256 канонічного запиту та його конфігурації. Нормалізація зберігає регістр власних назв і пунктуацію. Ключ враховує провайдер, модель, генерацію, версії промптів, інструментів і політик, корпус та індекс, публічну область доступу, мову відповіді й налаштування пошуку. У v1 мова відповіді — українська, дата зрізу не задана, вхідні фільтри порожні. Агент вибирає фільтри окремих пошуків під час виконання. Для читання з кешу сервер перевіряє прив’язку запису до запиту, схему відповіді, посилання й дозволений вміст. Клієнт отримує нові `response_id` і `trace_id` та ту саму перевірену відповідь. Витрати моделі для цього запиту — **0 токенів**. Перезапуск API починає роботу з порожнім логічним кешем. Ліміти запитів і бюджет залишаються в Redis.

За недоступного Redis захищений маршрут повертає `503 controls_unavailable` до виклику моделі. Якщо зв’язок зникає під час розрахунку за вже виконаний виклик, невивільнений резерв продовжує діяти. Збій необов’язкового запису в кеш після успішного розрахунку не перешкоджає доставці відповіді. Коли заголовки SSE уже передані, відмова в бюджеті або збій обліку стає термінальною подією `error`; для квоти поле `retry_after_seconds` вказує, коли повторити запит. `GET /healthz` перевіряє процес API окремо від Redis.

Шлюз перевіряє файли промптів і схем перед читанням та записом кешу. Якщо файл змінився під час роботи, наступний запит піде до моделі. Перезапуск завантажує нову версію політики. Корпус, модель та індекс ідентифікуються під час запуску сервера. Після заміни цих ресурсів перезапустіть API. За відсутності однозначної збірки індексу кеш вимкнений. У Redis зберігаються підписаний текст опублікованої відповіді, статус і публічні посилання. Питання, заголовки автентифікації, історія та кадри SSE не входять до запису.

Команда незалежної перевірки на **справжньому локальному Compose Redis** (із кореня worktree):

```powershell
.\hw4\.venv\Scripts\python.exe -m hw4.redis_smoke
```

Перевірка піднімає тимчасовий Compose-проєкт на окремому порту, запускає конкурентні резервування, повторне списання, перевіряє строки дії та прибирає власний проєкт. Для звичайного запуску API використовується Redis із розділу «Локальний запуск» з окремим томом для даних. Compose вмикає AOF і `noeviction`, щоб лічильники переживали перезапуски і не видалялися через брак пам’яті. Якщо API також працює у контейнері в тій самій мережі, задайте `HW4_REDIS_URL=redis://redis:6379/0`. [Результати перевірок Redis](../evals/hw4/REDIS_CONTROLS_20261210.md).

## Фоновий бриф за двома публічними джерелами

`POST /jobs` приймає два різні ідентифікатори документів публічного корпусу. Після запису в Redis сервер повертає HTTP 202, `job_id`, `status_url` і `trace_id`. Опитуйте `GET /jobs/{job_id}` з початковим API-ключем. Подання та кожне опитування займають один запит у поточному вікні. Воркер використовує той самий денний бюджет ключа, що й `/v1/ask`. Успішний бриф містить перевірені посилання на обидва вибрані джерела.

| Параметр сервера | Типове значення | Значення для черги |
|---|---:|---|
| `HW4_JOB_QUEUE_CAPACITY` | 32 | Максимум завдань в очікуванні |
| `HW4_JOB_RETAINED_CAPACITY` | 256 | Максимум записів усіх станів разом |
| `HW4_JOB_TTL_SECONDS` | 3600 | Строк зберігання від подання, у секундах |

Запускайте один процес API (`--workers 1`) на цю чергу. Він виконує одне завдання за раз. Коли черга або сховище записів заповнені, нове подання отримує HTTP 503. Перезапуск API підбирає збережені завдання в стані `queued`. Якщо завдання вже було `running`, власник побачить `interrupted` із причиною `worker_interrupted` і може подати нове завдання. [Локальна перевірка з перезапуском API та збереженням Redis](JOBS.md).

## Підтвердження нотатки в кампанії

Наведений приклад потребує `HW4_HUMAN_API_KEY` з правом `can_confirm` для
кампанії A. Запит просить агента підготувати нотатку, після чого людина
перевіряє точний заголовок і текст у приватному списку чернеток. Щоб stdin
curl передав український текст у UTF-8, задайте кодування для нативних команд.

```powershell
$OutputEncoding = [Console]::OutputEncoding = [System.Text.UTF8Encoding]::new($false)
$api = 'http://127.0.0.1:8000'
$sid = 'manual-' + [guid]::NewGuid().ToString('N')
$auth = "X-API-Key: $env:HW4_HUMAN_API_KEY"
$ask = @{ question='Save a note titled Camp with body Return at dawn.'; mode='campaign'; session_id=$sid; campaign='A' }
$ask | ConvertTo-Json -Compress | curl.exe -sS -H $auth -H 'Content-Type: application/json' --data-binary '@-' "$api/v1/ask"
$list = curl.exe -sS -H $auth "$api/v1/approvals?campaign=A&session_id=$sid" | ConvertFrom-Json
if (@($list.previews).Count -ne 1 -or -not $list.previews[0]) { throw 'Expected one pending preview' }
$p = $list.previews[0]
$p.payload | Format-List campaign,title,body
```

Після перегляду введіть `confirm` для запису або `cancel` для скасування.
Повторний `confirm` із тим самим operation ID, токеном і payload протягом
строку дії повертає підтвердження вже виконаної операції.

```powershell
$decision = Read-Host 'confirm / cancel'
if ($decision -cnotin @('confirm','cancel')) { throw 'Expected confirm or cancel' }
$review = @{ campaign='A'; session_id=$sid; payload=$p.payload; preview_token=$p.preview_token }
$review | ConvertTo-Json -Depth 4 -Compress | curl.exe -sS -H $auth -H 'Content-Type: application/json' --data-binary '@-' "$api/v1/approvals/$($p.operation_id)/$decision"
```

## Український текст у PowerShell

API повертає JSON із `Content-Type: application/json; charset=utf-8`, щоб
Windows PowerShell 5.1 правильно декодував український текст. Якщо бачите
`Ð...` або `Ñ...`, перезапустіть Uvicorn після оновлення коду: запущений
процес без `--reload` продовжує використовувати стару версію.

Для українського тексту в **запиті** також явно передавайте UTF-8:

```powershell
$body = @{ question = 'Чим ти можеш допомогти?'; session_id = 'manual-smoke-01' } | ConvertTo-Json -Compress
$response = Invoke-RestMethod -Method Post -Uri 'http://127.0.0.1:8000/chat' `
    -Headers @{ 'X-API-Key' = $env:HW4_HUMAN_API_KEY } `
    -ContentType 'application/json; charset=utf-8' `
    -Body ([System.Text.Encoding]::UTF8.GetBytes($body)) -TimeoutSec 240
$response | ConvertTo-Json -Depth 8
```

Цей запит запускає локальну генерацію. `invalid_model_output` — окрема
помилка формату відповіді моделі; виправлення кодування її не приховує й не усуває.

## Non-thinking профіль Qwen3-4B

Перевірка 2026-12-09 показала: встановлений `qwen3:4b` з digest `359d7dd4bcda…`
містить **Thinking-2507**, який підтримує лише thinking mode. `think=false`,
`/no_think` та закриття think-блоку в окремому шаблоні не дали відповіді без
міркувань у двох виміряних повторах. Це не проблема українського кодування.

Для non-thinking підготовлено окремий профіль на **інших вагах Instruct-2507**:
`prompts/hw4/ollama/qwen3_instruct_nothink_v1.Modelfile` → `qwen3-hw4-instruct:4b`.
Ваги завантажено; два нові повтори 2026-12-09 підтвердили відповіді без
міркувань у всіх чотирьох model calls. Обидва запити завершилися
`status=answer`, `stop_reason=final` за 30,187 та 14,031 с. Перший call
повертав звичайний текст, а правильний JSON — після штатного repair;
суворий тест «JSON із першої спроби» залишається **FAIL**.
[Актуальний звіт і сирі відповіді](../evals/hw4/QWEN3_INSTRUCT_CONFIRM_20261209/README.md)
містять команди повторення й ручного перезапуску API.
Це перевірка одного привітання, не повний behavioral baseline.
Експериментальні `qwen3-hw4-nothink:4b` та `qwen3-hw4-nothink-v2:4b` дали FAIL.

Для локального тесту через API виберіть `$env:HW4_OLLAMA_MODEL = 'qwen3-hw4-instruct:4b'`
та перезапустіть сервер зі своїми credentials/Ollama URL.
HTTP request не може змінювати provider model.
Runtime, строгий JSON parser і failure budgets залишаються тими самими.

## Перевірки без inference

```powershell
.\hw4\.venv\Scripts\python.exe -m unittest discover -s hw4/tests -v
.\hw3\.venv\Scripts\python.exe -m unittest discover -s hw3/tests
.\hw3\.venv\Scripts\python.exe -m unittest discover -s evals/hw3/tests
.\hw4\.venv\Scripts\python.exe -m hw4.status
```

На цьому ПК uv: `C:/PROJECTS/r_d_course_DM_assistant/.tools/bin/uv.exe`.
Tests використовують controlled awaitable models/async transports, actual temporary
MCP/SQLite та контрольований blocking search. Вони перевіряють конкурентність,
ізоляцію, cancellation, cleanup, payload/usage/error contracts; це **не**
behavioral quality baseline на реальній моделі.

[Baseline inventory](../evals/hw4/README.md),
[async seam evidence](../evals/hw4/ASYNC_SEAM_20261208.md),
[перевірка API v1](../evals/hw4/V1_API_20261210.md).
Первинний `hw4.baseline` очікувано показує попередні й поточні зміни runtime;
його manifest не переписували. Старі звіти збережені як історичні результати.

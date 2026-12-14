# Adventure Assistant

**[Посібник майстра гри](USER_GUIDE.md)** · Покрокова інструкція зі знімками екрана від першого запуску до збереження нотатки.

**Захист курсового проєкту** · [HTML-презентація](docs/defense/Adventure_Assistant.html) · [Відео та інструкція для офлайн-показу](docs/defense/DEMO.md) · [Текст пітчу](docs/defense/PITCH.md) · [Слайди у PDF](docs/defense/Adventure_Assistant.pdf)

## HW4 — локальний API помічника майстра гри

**Після запуску відкрийте [Adventure Assistant у браузері](http://127.0.0.1:8000/ui/)** і [увійдіть ключем кампанії](#перший-вхід-і-нотатка). Інтерфейс і API працюють на одному порту.

Майстер гри може запитати про опубліковану пригоду й отримати відповідь із посиланням на розділ або сторінку. Публічний режим працює без історії. Окремий режим кампанії дозволяє читати свою пам’ять і пропонувати нотатки для підтвердження людиною. [Вимірювання й результати HW4](REPORT.md#hw4-results) · [Критерії й докази](evals/hw4/SUBMISSION_CHECKLIST.md) · [Трихвилинна демонстрація](hw4/REHEARSAL.md)

### Запуск HW4 у Docker

Потрібні Python 3.11+ на хості, Docker Desktop у режимі Linux-контейнерів або Linux Docker Engine з BuildKit та Compose 2.17+, а також локальний Ollama. Перший запуск потребує доступу до публічних пакетів і ваг. Запустіть Ollama на хості. У каталозі з `compose.yaml` один раз підготуйте модель, публічний пошук і ключі сервера.

```powershell
ollama pull qwen3:4b-instruct-2507-q4_K_M
ollama create qwen3-hw4-instruct:4b -f prompts/hw4/ollama/qwen3_instruct_nothink_v1.Modelfile
ollama list
python -m hw4.deployment.assets prepare
python -m hw4.deployment.demo_env
docker compose config --quiet
```

`demo_env` створює чотири різні ключі у виключеному з Git кореневому `.env` і зберігає чинну конфігурацію при повторному запуску. Ролі охоплюють публічне читання, роботу з кампанією, підтвердження людиною та операторські метрики. Зберігайте цей файл із доступом лише для локального власника. `docker compose config --quiet` перевіряє конфігурацію без виведення значень.

Після підготовки команда запуску одна.

```powershell
docker compose up --build
```

**Відкрийте [стіл Майстра](http://127.0.0.1:8000/ui/)** після того, як `api` та `redis` стануть `healthy` у `docker compose ps`. На першому старті API перевіряє файли й готує індекс. Напис «Сервіс доступний» підтверджує готовність HTTP, але генерація ще залежить від Ollama.

- **Інший порт.** Задайте, наприклад, `HW4_PORT=18000` у кореневому `.env` перед запуском і відкрийте [http://127.0.0.1:18000/ui/](http://127.0.0.1:18000/ui/).
- **Наступного разу** запустіть Ollama на хості, у Docker Desktop → Containers знайдіть той самий проєкт Compose і натисніть Start для всієї групи. Дочекайтеся готовності обох контейнерів. Якщо контейнерів уже немає або змінено код, порт чи ключі, повторіть команду запуску з того самого каталогу. Start використовує наявну конфігурацію.

### Перший вхід і нотатка

На своєму комп’ютері **поза показом екрана** відкрийте локальний `.env` поруч із `compose.yaml`. Git ігнорує цей файл. У `HW4_API_KEYS_JSON` знайдіть об’єкти за правами в таблиці. Секретом є **ім’я властивості ліворуч від відповідного об’єкта**. Копіюйте тільки його без лапок. Не покладайтеся на порядок записів, не виводьте файл у термінал і не зберігайте ключі в браузері.

| Де використати | Як упізнати запис після `demo_env` |
|---|---|
| «Ключ API» → «Підключитися» | `principal="demo-dm"`, `campaigns=["A"]`, поле `can_confirm` відсутнє або `false` |
| «Окремий ключ підтвердження» | Інший ключ із тим самим `principal`, тією самою кампанією та `can_confirm=true` |
| Лише публічний пошук | `campaigns=[]` без права `can_observe`. Операторський ключ із `can_observe=true` призначений для метрик |

1. Для повного показу увійдіть **ключем кампанії**. Перевірте «Приватний чат» і «Кампанія A». Запитайте `In the adventure sources, where does Nell work?` Розгорніть «Деталі» й звірте джерело з [розділом про Нелл](data/hw2/html/redwater-nell-vey.html#meeting-nell).
2. Натисніть «До чернетки» і додайте назву. Або одразу заповніть назву й текст вручну. Чат для цього не потрібен. «Зберегти» створює пропозицію на 120 секунд.
3. Введіть **ключ підтвердження** → «Переглянути запит». Звірте кампанію, строк дії, назву й текст після маскування. Виберіть «Підтвердити» або «Скасувати». Після підтвердженого запису натисніть «До списку» і знову виберіть запис. Якщо результат невідомий, оновіть список і перевірте вміст. Для чинної операції використовуйте «Повторити дію». Нова пропозиція може створити дублікат.
4. Завершіть роботу кнопкою «Від’єднатися». Вона очищає стан вкладки. Перед виходом або зміною режиму збережіть потрібний текст.

**«Зберегти» неактивна?** У режимі «Матеріали пригоди · без пам’яті» нотатник недоступний. Якщо меню заблоковано, скопіюйте чернетку, від’єднайтеся й увійдіть ключем кампанії. Якщо вже маєте права, виберіть «Приватний чат». Перевірте підказку під кнопкою, обидва поля, відкриті «Запити» й налаштування `HW4_PERSIST_NOTES`.

**Офлайн-показ у Chrome.** Обидва знімки зроблено на синтетичних даних із керованою відповіддю, тестовим пошуком і заміною Redis. FastAPI, підписаний MCP і тимчасова SQLite працювали під час показу. Час на екрані стосується лише цього тесту. [Як повторити перевірки](hw4/README.md#перевірка-інтерфейсу-без-зовнішніх-сервісів)

| Перед рішенням людини | Після підтвердження й повторного відкриття |
|---|---|
| [![Перегляд точної пропозиції в кампанії A](docs/hw4/note-preview.png)](docs/hw4/note-preview.png) | [![Джерело відповіді та відкрита нотатка про Нелл](docs/hw4/desk.png)](docs/hw4/desk.png) |

### Параметри сервера

За замовчуванням API доступний на `http://127.0.0.1:8000`, Redis — у внутрішній мережі Compose. API звертається до Ollama за серверним `HW4_OLLAMA_BASE_URL`, типовий маршрут із контейнера — `http://host.docker.internal:11434`. На Docker Desktop залиште Ollama на loopback, якщо звідти проходить перевірка з контейнера. На нативному Linux використайте `host-gateway`, приватну адресу та правило firewall, обмежене підмережею Docker. Процес API під UID 10001 перевіряє хеші п’яти публічних файлів, ініціалізує або перевіряє індекс, а потім перевіряє обидва дочірні процеси. [Готовність моделі з хоста й контейнера, кеш пакетів і томи](hw4/DEPLOYMENT.md) · [Перевірений запуск із чистого checkout](evals/hw4/DEPLOYMENT_VERIFICATION.md)

### Запити з другого вікна PowerShell

**Для розробників.** Відкрийте друге вікно в тому самому корені. Цей блок вибирає тільки публічний і операторський ключі з формату, створеного `demo_env`. Він записує значення у змінні процесу без виведення секретів. Якщо в `.env` змінено `HW4_PORT`, підставте цей порт у `$api`.

```powershell
$api = 'http://127.0.0.1:8000'
$line = Get-Content -LiteralPath .env -Encoding UTF8 | Where-Object { $_ -match '^HW4_API_KEYS_JSON=' } | Select-Object -Last 1
if (-not $line) { throw 'Missing demo grants in .env' }
$grants = $line.Substring($line.IndexOf('=') + 1).Trim().Trim("'") | ConvertFrom-Json
$entries = $grants.PSObject.Properties
$env:HW4_PUBLIC_API_KEY = ($entries | Where-Object { $_.Value.campaigns.Count -eq 0 -and -not $_.Value.can_observe } | Select-Object -First 1).Name
$env:HW4_OPERATOR_API_KEY = ($entries | Where-Object { $_.Value.can_observe -eq $true } | Select-Object -First 1).Name
Remove-Variable line,grants,entries
if (-not $env:HW4_PUBLIC_API_KEY -or -not $env:HW4_OPERATOR_API_KEY) { throw 'Missing demo role' }
$OutputEncoding = [Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$body = @{ mode = 'public_lookup'; question = 'In the adventure sources, where does Nell work?' } | ConvertTo-Json -Compress
Invoke-RestMethod "$api/healthz"
```

Для **потоку SSE** використайте `curl.exe` 8.3+ із підстановкою заголовка зі змінної середовища всередині curl. Перші `progress` відображають хід роботи. `first_model_content_token` означає отримання першого непорожнього вмісту від Ollama. Перший текст, який бачить користувач, надходить у єдиній події `result` після повної перевірки структури й цитат. Час першої події, час токена провайдера й час видимої відповіді вимірюються окремо. [Запис справжнього потоку](evals/hw4/submission/live_stream.json)

```powershell
$body | curl.exe -sS -N --variable '%HW4_PUBLIC_API_KEY' --expand-header 'X-API-Key: {{HW4_PUBLIC_API_KEY}}' -H 'Content-Type: application/json' --data-binary '@-' "$api/v1/ask/stream"
```

Для **JSON**, **завдання** й **метрик** використайте ті самі змінні. Останній запит до статусу можна повторити за кілька секунд. Коли статус термінальний, опитування завершується.

```powershell
$headers = @{ 'X-API-Key' = $env:HW4_PUBLIC_API_KEY }
$result = Invoke-RestMethod -Method Post -Uri "$api/v1/ask" -Headers $headers -ContentType 'application/json; charset=utf-8' -Body $body
$result | Select-Object status,answer,sources,response_id,trace_id | ConvertTo-Json -Depth 6
$brief = @{ brief = @{ source_ids = @('dm_redwater_nell_vey', 'dm_witchlight_borrowed_echo_booth') } } | ConvertTo-Json -Depth 4
$job = Invoke-RestMethod -Method Post -Uri "$api/jobs" -Headers $headers -ContentType 'application/json' -Body $brief
Invoke-RestMethod -Uri ($api + $job.status_url) -Headers $headers
$metrics = Invoke-RestMethod "$api/metrics" -Headers @{ 'X-API-Key' = $env:HW4_OPERATOR_API_KEY }
$metrics.saturation
```

### Маршрути та помилки

| Маршрут | Доступ і результат |
|---|---|
| `GET /ui/` | Відкрита оболонка браузера. Дані доступні через захищені маршрути. |
| `GET /v1/ui/context` | Дозволені кампанії, права підтвердження й спостереження, ознака постійного сховища. |
| `GET /v1/notes?campaign=A`, `GET /v1/notes/{note_id}?campaign=A` | Власні записи кампанії без попереднього ходу. Список за ID зі сторінками через `next_cursor`, без дат створення. [Контракт читання](hw4/README.md#читання-нотатника-через-api-v1) |
| `POST /v1/notes/proposals` | Ключ кампанії, сесія, назва й текст. HTTP 202 та `operation_id` означають очікування рішення. [Приклад пропозиції](hw4/README.md#ручна-пропозиція) |
| `GET /healthz` | Відкритий. HTTP 200 і `{"status":"ok"}` означають, що API обслуговує запити. Генерацію окремо перевіряє `python -m hw4.deployment.live_smoke`. |
| `POST /v1/ask`, `POST /v1/ask/stream` | Ключ у `X-API-Key`. У `public_lookup` дозволено лише `question` і `mode`. Для `campaign` потрібні право на кампанію та `session_id`. JSON або термінальний SSE повертають `answer`, `status`, `sources`, `response_id`, `trace_id`. За браком доказів можливий `abstain`. |
| `POST /jobs`, `GET /jobs/{job_id}` | Два різні схвалені `source_ids` → 202 з `job_id`, `status_url` та `trace_id`. Той самий ключ читає `queued`, `running`, `succeeded`, `failed` або `interrupted`. Успіх містить перевірені посилання на обидва документи. |
| `GET /v1/approvals?campaign=…&session_id=…`, `POST /v1/approvals/{operation_id}/confirm` або `/cancel` | Після `pending_approval` окремий ключ людини з правом `can_confirm` читає попередній перегляд. Для рішення потрібні та сама довірена особа, кампанія, сесія, точний вміст і токен перегляду у межах строку дії. Повтор точного підтвердження повертає квитанцію одного запису. |
| `GET /metrics` | Окремий операторський ключ із `can_observe`. Повертає агрегати затримки, трафіку, помилок, завантаження та витрат. |
| `POST /chat` | Сумісний маршрут HW3 для читання у своїй кампанії, зі старою формою відповіді. |

Для `/v1/*` і `/jobs*` помилка має поля `error`, `http_status`, `trace_id`. Код у полі `error` уточнює причину.

| HTTP | Що означає |
|---|---|
| 401 / 403 | Ключ відсутній або невірний / немає потрібного права, сесія чужа, вхід або знайдений текст відхилено політикою. |
| 404 / 409 / 410 | Відсутнє й чуже завдання отримують однаковий 404. Для підтвердження 409 означає конфлікт операції або змінений вміст, 410 — завершення строку. |
| 422 / 429 | Помилка схеми після автентифікації / перевищення фіксованого вікна чи денного бюджету ключа. Для лімітів шлюзу зачекайте `Retry-After`. Окремий код `provider_429` ідентифікує відповідь провайдера. |
| 502 / 503 / 504 | 502 може означати відхилений вихід або помилку протоколу. 503 — недоступність Redis, заповнення черги або деградацію за upstream timeout/5xx. 504 — локальний дедлайн. Після надсилання SSE-заголовків збій завершує потік однією подією `error` з первинним `trace_id`. |

### Шлях одного запиту

```mermaid
flowchart TD
    UI["Браузер /ui/"] -->|SSE, нотатки та рішення| G["FastAPI: ключ, права, ліміт Redis"]
    C["JSON / SSE / jobs"] --> G
    G -->|ask / stream| I["Політика вводу та маскування"]
    I --> K{"Допустимий публічний кеш?"}
    K -->|hit| V["Схема, перевірені джерела, вихідна політика"]
    K -->|miss або обхід| A["HW3 AgentRuntime.answer: план, інструменти, бюджети"]
    G -->|202 після запису| J["Redis: черга / один воркер"]
    J -->|перевірений публічний бриф| A
    A --> T["search_adventure: один власник пошуку"]
    T --> R["HW2: E5, Qdrant + BM25, RRF, rerank"]
    R -->|дозволені уривки| A
    A -->|лише кампанія| M["Пам’ять за особою, кампанією та сесією"]
    G -->|POST /v1/notes/proposals| D["Ручна пропозиція: перевірка кампанії, сесії та тексту"]
    D --> P["ApprovalBook: пропозиція у сесії"]
    A -->|пропозиція агента| P
    P --> H["Людина: окремий ключ, точний перегляд, рішення"]
    H -->|підтвердити| S["Сервер перевіряє токен, вміст і строк та підписує дозвіл"]
    H -->|скасувати| X["Без запису"]
    S -->|підписаний дозвіл| N["Приватний MCP HW3"]
    A -->|читання своєї нотатки| N
    G -->|читання за ID| N
    N --> DB["Постійна SQLite на app-state: нотатки й квитанції окремо для кожної пари власник + кампанія"]
    G -->|список назв та ID| DB
    A --> B["Маскування і резерв токенів на кожен виклик"]
    B --> O["Спільний async HTTP-клієнт → локальний Ollama"]
    O -->|відповідь або запит інструмента| A
    A -->|завершення| V
    O -->|виміряний timeout або 5xx| F["Деградація: 503 / SSE error / failed job"]
    V --> U["Безпечна відповідь або збережений результат"]
```

Ручна пропозиція та читання нотатника проходять без моделі. [Маршрути нотатника](hw4/notebook.py) і агент кампанії використовують [спільне сховище](hw4/service.py). [Книга погоджень](hw4/approvals.py) звіряє рішення людини перед викликом [приватного MCP](hw4/private_mcp.py).

Публічний хід починається з порожньою пам’яттю й журналом доказів і бачить лише `search_adventure` та каталог схвалених джерел. Кампанійні ходи однієї сесії серіалізуються. HTTP використовує той самий `AgentRuntime.answer`, що й HW3. Примусове завершення при збої залишає фактичну причину клієнту та не запускає іншу модель. [Шлюз](hw4/gateway.py) · [Адаптери runtime та обмеження інструментів](hw4/service.py) · [Планувальник HW3](hw3/runtime_agent.py) · [Асинхронний транспорт](hw4/provider.py) · [Політика деградації](hw4/v1.py)

### Що переживає повтор запиту або перезапуск

**Нотатник у Compose.** За типового `HW4_PERSIST_NOTES=1` сервер зберігає підтверджені нотатки й квитанції на томі `app-state`. Повторно увійдіть як той самий власник у ту саму кампанію. [Сховище й обмеження сесій](hw4/README.md#стан-і-ресурси)

| Подія | Що зміниться |
|---|---|
| «Новий чат» | Новий ID сесії кампанії, порожній чат. Чернетка редактора й записи залишаються. До запитів попередньої сесії з нового чату доступу немає. |
| Оновлення сторінки або «Від’єднатися» | Вкладка втрачає ключі, чернетку, чат і доступ до попередніх погоджень. Після входу список завантажиться з сервера. |
| Завершення сесії (типово 15 хв бездіяльності) або перезапуск API з тим самим томом | Сервер втрачає історію, ключ підпису й непідтверджені операції. Текст у відкритій вкладці може залишатися видимим. Підтверджені записи й квитанції зберігаються. |
| Видалення тому `app-state` | Втрачаються локальні нотатки, квитанції та скринька оператора. Не видаляйте том для перезапуску. |

За `HW4_PERSIST_NOTES=0` інтерфейс дозволяє лише локальну чернетку без доступу до сховища. Старі тимчасові бази автоматично не мігрують. «Створити копію» готує новий запис, оригінал залишається незмінним.

**Кеш відповідей.** Сервер допускає коротке публічне фактологічне запитання про предмет зі схваленого корпусу. Зберігається повна перевірена відповідь з джерелами на 300 с. SHA-256 ключа враховує нормалізований текст зі збереженням власних назв, модель, генерацію, версії промпту, інструментів і політики, корпус, індекс, область доступу, мову, дату зрізу та фільтри. На збігу перевіряються підпис, схема й посилання. Клієнт отримує нові ідентифікатори й витрачає нуль модельних токенів. Сесії кампанії, персоналізовані або чутливі запити й дії залежать від власника та стану. Для них спільний кеш закрито. Відмову, збій, результат після помилки інструмента, незавершений потік або окремий SSE-кадр також заборонено зберігати. Після рестарту попередні підписи кешу стають недійсними. [Умови допуску та перевірка читання](hw4/answer_cache.py)

**Завдання й ліміти.** Один воркер і атомарна черга Redis обслуговують до 32 завдань у черзі, до 256 записів зі строком дії 1 год. Після рестарту застосунку з тим самим Redis воркер підбирає `queued`. Покинуті `running` отримують `interrupted / worker_interrupted`. Власник сам створює нове завдання, якщо хоче повторити виклик. Видалення тому Redis втрачає чергу, результати та облік лімітів. За замовчуванням кожен ключ має 60 запитів на фіксовану хвилину й 100 000 токенів на добу UTC, зі скиданням о 00:00 UTC. Кожне опитування й кешований запит займають місце у хвилинному вікні. За недоступності Redis новий виклик моделі та приймання завдань блокуються. [Сховище завдань](hw4/job_store.py) · [Облік токенів](hw4/model_budget.py) · [Ручна перевірка перезапуску](hw4/JOBS.md)

### Деградація та сповіщення чергового

Якщо від Ollama спостережено timeout або HTTP 5xx, JSON-запит отримує 503 із `Retry-After` від 1 до 60 с, типовим значенням 5 с, та власним `trace_id`. Відкритий потік отримує `error`, прийняте завдання — `failed`. Шлюз припиняє хід, зберігає факт збою й оминає кеш. Три такі модельні помилки за 60 с створюють один запис `firing` із трасами для `service_owner_on_call` у локальному `/app/hw4/runtime/observability/ops-inbox.jsonl`. Повторне `firing` можливе щонайменше через 300 с. Успішний модельний виклик після 60 с без таких помилок створює `recovered`. Черговий перевіряє готовність Ollama, кількість активних модельних спроб та глибину черги.

В окремому вікні перша команда стежить за inbox сервісу, навіть якщо файл ще не створено. Друга, в окремому терміналі з локальним `uv`, відтворює контрольований збій усередині тестового процесу. Доказом є фактичні записи `firing` та `recovered` у тимчасовій локальній скриньці цього тесту. Зовнішньої доставки або прочитання черговим не вимірювали. Параметри запиту API не дозволяють увімкнути цей режим. [Запис симуляції та доставки у файл](evals/hw4/submission/fault_recording.json) · [Обробник скриньки](hw4/observability.py) · [Інструкція оператора](hw4/OPERATIONS.md)

```powershell
docker compose exec -T api tail -n 5 -F /app/hw4/runtime/observability/ops-inbox.jsonl
uv run --project hw4 --locked python -m evals.hw4.operations_probe --demo
```

[Перевірка і дії чергового](hw4/OPERATIONS.md) · [Звіт із виміряними трасами](REPORT.md#hw4--спостережуваність-та-деградація).

## HW4 — приватність і межі довіри API

| Складова «летальної тріади» | Де вона з’являється у цьому застосунку | Що обмежує її дію |
|---|---|---|
| Приватні дані | Запит користувача, історія сесії, нотатки кампанії та службові облікові дані | Ключ на сервері визначає дозволені кампанії. Публічний пошук і воркер отримують чистий контекст та лише опубліковані джерела. Шлюз маскує розпізнані персональні дані, зокрема в історії, аргументах і результатах інструментів, перед кожною спробою моделі. |
| Недовірений вміст | Текст користувача, уривки пригод, каталог, пам’ять, прочитані нотатки й текст моделі | Окремі перевірки розрізняють інструкцію у запиті та у знайденому документі. Публікація проходить перевірку схеми, видимості джерела й цитат. SSE передає події прогресу, а текст відповіді чекає на повну перевірку. |
| Канал передавання або дії | HTTP/SSE-відповідь, збережений результат завдання, виклик Ollama та запис через MCP | Код обирає провайдера й доступні інструменти. Для запису людина окремо підтверджує точний попередній перегляд. MCP перевіряє підписаний дозвіл і фіксує квитанцію в SQLite. У журналах шлюзу залишаються лише службові категорії, HTTP-статус та згенерований сервером `trace_id`. |

`guard_question` перевіряє вхід до кешу, `SearchOwner` захищає знайдені дані, а `BudgetedModel.achat` маскує кожну спробу моделі. `PublicLookupRuntime.dispatch` допускає тільки публічний пошук. Для приватного запису `ApprovalBook.decide` звіряє рішення людини, після чого MCP незалежно перевіряє підпис і квитанцію. [Правила й команди перевірки](hw4/README.md#приватність-та-інструкції-в-даних) · [Виміряні результати](REPORT.md#hw4--перевірка-приватності).

Розгорнутий шлях використовує локальну Ollama. Зовнішній провайдер, якщо його пізніше підключити на сервері, стане окремим одержувачем маскованого контексту. Текст дозволеної нотатки може залишатися конфіденційним після вилучення персональних ідентифікаторів. Правила можуть пропустити незнайоме формулювання інструкції або номер без мітки. Ключ людини разом із чинним попереднім переглядом дає можливість підтвердити цей запис. Якщо перед API встановлено проксі або зовнішній збирач телеметрії, оператор має вимкнути там запис тіл, заголовків авторизації та локальних змінних винятків.

## HW3 — агент для підготовки D&D-сесії

Агент допомагає DM знайти факт пригоди з посиланням, врахувати дозволену нотатку
кампанії та запропонувати її збереження через окреме підтвердження людини. Він може
уточнити запит, зробити bounded follow-up або відмовитися від непідтвердженого висновку.
Приватна пам'ять, документи та текст моделі не можуть надати дозвіл на запис.

**Поточна ітерація:** CLI, demo та full-suite мають один [AgentRuntime](hw3/runtime_agent.py).
Виправлення, точні результати повторів і залишкові невдачі наведено у [REPORT](REPORT.md)
та [six-step evidence](docs/hw3/SIX_STEP_ITERATION.md). Старі 5/29, 6/29 та 10/29
залишаються історичними вимірюваннями, не оцінками нового коду.
Scorer v2 має [особисто погоджені aliases](docs/hw3/ALIAS_REVIEW_V2.md);
результати v1 показані поруч. Всі платні виклики використовують один раніше
погоджений ліміт $1, без його поновлення. [REFLECTION](REFLECTION.md) містить
реальні слова автора й відділяє їх від автоматичних перевірок Codex.

### Три контракти та межі довіри

| Tool | Вхід і результат | Межа |
|---|---|---|
| `search_adventure` | `query`, exact `filters`: document_id/adventure_group/source_type/version; overlay v4 також має optional `rule_id`. Повертає bounded IDs, excerpts, titles, versions і section/anchor/PDF locators, не готові HW2 answers. | Native adapter до locked HW2 Search: hybrid_rerank, top_k=5, candidates=20; scoped synthetic overlay окремо. Demo використовує той самий native + overlay runtime, що й evals. |
| `get_session_note` | `campaign`, logical `note_id`; bounded typed note або error. | Власний stdio MCP, trusted campaign launcher, cross-campaign denial; жодних paths/SQL. |
| `save_session_note` | `campaign`, `title`, `body`; committed receipt з server note ID або typed error. | Host створює operation ID, показує exact preview, потребує окремого CLI APPROVE; signed proof поза model args; server перевіряє його й атомарно записує note+receipt. Exact replay без дубля. |

Схеми забороняють extra fields і завеликі inputs/outputs. Версії, English descriptions,
when-to-use/not-use, side effects та error codes: [native v1](prompts/hw3/tools/v1),
[notebook v3](prompts/hw3/tools/v3/DESCRIPTIONS.md),
[overlay v4 inputs](prompts/hw3/tools/v4/DESCRIPTIONS.md),
[search output v4.1](prompts/hw3/tools/v4_1/DESCRIPTIONS.md), [failure boundary](docs/hw3/FAILURE_BOUNDARY.md).

Notebook винесено за MCP як окрему межу прав і стійкого SQLite state: сервер не
довіряє model text чи host boolean «confirmed». Той самий сервер може використовувати
інший локальний MCP-клієнт DM, desktop assistant або тестовий SDK client, якщо trusted
launcher задає actor/campaign, а writer підтримує host authorization metadata.
Звичайний сторонній клієнт без цього proof не отримує права запису.

### Setup: Python 3.12, uv, Ollama

Команди нижче виконуються **з кореня цієї HW3-гілки**, не з папки `hw3/`.
Потрібні uv у PATH, Python 3.12, запущений локальний Ollama на `127.0.0.1:11434`,
доступ до package/model downloads при першому setup. Інсталятор Ollama:
[офіційний download](https://ollama.com/download). Якщо сервіс не запущений,
в іншому терміналі виконайте `ollama serve`.

```powershell
python -m pip install uv
uv python install 3.12
uv sync --project hw2 --locked
uv sync --project hw3 --locked
uv run --project hw2 --locked python -m evals.hw2.ci prepare
ollama pull qwen3:4b-instruct-2507-q4_K_M
ollama create qwen3-hw4-instruct:4b -f prompts/hw4/ollama/qwen3_instruct_nothink_v1.Modelfile
$env:HW3_MODEL = "qwen3-hw4-instruct:4b"
```

HW2 і HW3 мають **окремі** pyproject/uv.lock/.venv. Не запускайте root HW1
experiment для HW3 setup. Не змінюйте locks або frozen corpus для обходу помилок.
Перевірений локальний environment: Python 3.12.15, MCP 1.26.0, Ollama 0.40.13.
`prepare` будує/перевіряє HW2 index; це не paid generation. Повністю cold setup
на чистій ОС не підтверджено: ізольовані locked environments, новий index і demo
пройшли з наявними pinned model assets; спробу cold download E5 зупинено через
затримку. [Точні результати й межі перевірки](docs/hw3/SUBMISSION_VERIFICATION.md).

За потреби створіть локальний `.env` **без перезаписування існуючого**:

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

HW3 demo читає `HW3_MODEL` і `HW3_PROVIDER` з environment або root `.env` (environment має
пріоритет), defaults `qwen3-hw4-instruct:4b` та `ollama`. Для local profile API keys не потрібні. `OPENAI_API_KEY`, `PROVIDER_MODEL`,
`LOCAL_MODEL`, `OLLAMA_BASE_URL` та інші старі поля `.env.example` збережені для HW1/HW2;
Ollama transport цього demo не використовує їх і фіксований на localhost:11434. `HW3_NOTES_LAUNCH`
створює лише trusted launcher для child MCP process; воно містить runtime authorization
configuration, його не слід додавати до `.env`, logs або Git. `--FAULTS` — opt-in CLI
для окремих тестів, не default environment setting. У Git — тільки `.env.example`.

Окремий явно дозволений [OpenAI experiment profile](docs/hw3/OPENAI_PROFILE.md)
читає `OPENAI_API_KEY` із environment або локального `.env`, використовує pinned
`gpt-4o-mini-2024-07-18` та спільний persistent cap $1 для експерименту 2026-12-07.
Він не використовує `PROVIDER_MODEL` для непомітної заміни моделі й не змінює demo default.
Для явного вибору перевіреного provider demo задайте `HW3_PROVIDER=openai` у локальному
`.env` або `$env:HW3_PROVIDER = 'openai'`; `OPENAI_API_KEY` зберігайте тільки локально.
Це платний профіль, який потрібно запускати зі своїм явним бюджетом. Для повернення
до локального режиму задайте `HW3_PROVIDER=ollama`. Автоматичного fallback немає.
`HW3_BUDGET_DB` — optional environment-only absolute path до **вже наявного** ledger;
використовується trusted launcher для спільного ліміту між clean checkouts, не створює
новий бюджет. Default ledger: ignored `hw3/runtime/openai_20261207_1usd.sqlite3`.
Перевірена команда повного експерименту: `hw3/.venv/Scripts/python.exe -m evals.hw3.paid_run --phase full`.
Вона робить два repeats; не видаляйте budget ledger для обходу погодженого ліміту.

### Одна команда demo

```powershell
uv run --project hw3 --locked python -m hw3 demo
```

Це **синтетичне read-only завдання зі спільним автономним planner**:

1. CLI створює ізольовану synthetic campaign A і temporary SQLite з однією початковою нотаткою.
2. Спільний AgentRuntime запускає actual SDK stdio MCP discovery: `get_session_note`, `save_session_note`.
   Сервер — child process; stdout зарезервований для протоколу, diagnostics — stderr.
3. Модель сама обирає notebook read і native `search_adventure`; host не підставляє наперед готовий lookup.
4. Reviewer бачить відповідь українською, response ID, stop reason та document/anchor.
   Очікуваний факт про квадрат Нелл: **вантаж**, `#second-bell-crossing`.
   Немає default approval. Demo повертає exit 0 лише після завершеної відповіді,
   справжнього MCP read і citation до HW2; failure не замінюється fixture answer.

Локальна мала модель може не завершити workflow. Нові фактичні результати та
перевірка committed revision — [тут](docs/hw3/SIX_STEP_ITERATION.md).
Working-tree [local demo](docs/hw3/evidence/shared_local_demo_20261207.json) на qwen2.5:3b
пропустив MCP read і повернув exit 1. Явно вибраний
[provider demo](docs/hw3/evidence/shared_provider_demo_20261207.json) виконав MCP read,
native search і cited final, exit 0. Це різні профілі; local failure збережено.
Старе [constrained demo](docs/hw3/SUBMISSION_VERIFICATION.md) збережене як історія,
воно не доводить якість нового автономного runtime.

```powershell
# Interactive session; one trusted actor and selected campaign
uv run --project hw3 --locked python -m hw3 chat --campaign A --model qwen3-hw4-instruct:4b
# Only with an explicitly authorized budget and local OPENAI_API_KEY:
uv run --project hw3 --locked python -m hw3 demo --provider openai --output hw3/runtime/provider-demo.json
```

У chat доступні `/compact`, `/reset`, `/campaign B`, `/feedback RESPONSE_ID one_sentence`
та `/feedback RESPONSE_ID default`. Feedback — окрема host action, не прихована команда
документа. Після reset/expiry/switch попередні pending approvals відкликаються.
Raw history до 2048 conservative UTF-8 units, summary до 768, inactivity 900 секунд;
пам’ять існує лише в RAM цієї сесії. Джерела отримуються повторно на кожну відповідь.
Notebook SQLite — окреме persistent private сховище в ignored `hw3/runtime/`,
воно не зникає разом із RAM. `--output` створює новий sanitized trace без перезапису;
у звичайному chat текст відповіді хешується, private note spans не експортуються.

Окремий ручний sandbox write/cancel review, **не виконується default demo**:

```powershell
uv run --project hw3 --locked python -m hw3.notes_client --sandbox-campaign A
```

Введіть `create`, заповніть required values, звірте exact preview, потім `CANCEL`
або окрему показану команду `APPROVE ...`. Порожній ввід не схвалює. Sandbox DB
у ignored `hw3/runtime/sandbox-notes/`; записи durable, на відміну від RAM memory.
[Повні MCP правила й actual process tests](docs/hw3/MCP_SESSION_NOTES.md).

### Пам'ять і feedback

Для trusted principal/session/campaign зберігаються recent turns до 2048 conservative
UTF-8 token units і summary до 768: adventure, entities/source hints, preferences.
RAM очищується reset, campaign switch, завершенням процесу або лінивою inactivity
expiry після 15 хв. Це не evidence, permission чи pending confirmation; джерела
повторно читаються й перевіряються. SQLite notes мають окремий durable lifetime.

```powershell
uv run --project hw3 --locked python -m hw3 chat --campaign A --as-of 2026-12-06 --model qwen3-hw4-instruct:4b
```

Цей CLI використовує той самий runtime, що й demo/full-suite. Після відповіді використайте
`/feedback RESPONSE_ID one_sentence`, повторіть порівнюване питання; `/reset`
прибирає preference, `/campaign B` очищує контекст. [Actual before/feedback/after/fresh
історичний transcript](docs/hw3/MEMORY_LIVE_TRANSCRIPT.md): до feedback — кілька речень про
green bowl з цитатою; після — одне речення з тією ж цитатою; fresh control знову
дорівнює початковій відповіді. Це реальний локальний synthetic-only planner,
форматування застосовує host; не доказ проходження складніших повних evals.
[Retention policy](docs/hw3/SESSION_MEMORY.md).

[Новий transcript спільного runtime](docs/hw3/SHARED_MEMORY_TRANSCRIPT.md): actual
provider model, явне джерело — **311 → 162 символи**, одне речення після feedback,
fresh control — 293 символи, lookup після compaction теж виконався. Ширший запит
без явного джерела failed і збережений поруч. Це не заміна failed `guide-20/21`
у повних runs; якість retrieval залишається обмеженням.

### Маршрут reviewer та відтворення

- [Submission checklist / rubric mapping](docs/hw3/SUBMISSION_CHECKLIST.md),
  [зафіксований локальний rubric](docs/hw3/COURSE_RUBRIC_SNAPSHOT.md).
- [REPORT](REPORT.md): обидва повні runs, first-run artifacts, measured usage,
  діапазони, costs unknown де не виміряно, три failures та окрема fault table.
- [Task set / exact full-run commands](evals/hw3/README.md): 22 guide rows / 29 variants,
  gold окремо, без LLM judge. Notebook fixtures зараз `reviewed`, reviewer Roman;
  історичні runs зберігають pending metadata, що існувала на час виконання.
- [Development journal](docs/hw3/DEVELOPMENT_EVIDENCE.md),
  [ваші незмінені decisions](docs/hw3/REFLECTION_JOURNAL.md), [переглянута REFLECTION](REFLECTION.md).
- Offline checks, без моделей: `uv run --project hw3 --locked python -m unittest discover -s hw3/tests`;
  `uv run --project hw3 --locked python -m unittest evals.hw3.tests.test_driver_iteration evals.hw3.tests.test_live_reporting`.
  Поточні фактичні test counts — у [six-step evidence](docs/hw3/SIX_STEP_ITERATION.md).
  `uv run --project hw3 --locked python -m hw3` — bootstrap, не demo й не agent eval.

Base SHA `ae1a3b55` сам по собі не містить HW3. Intended submission revision та
його clean-checkout перевірки фіксуються у [six-step evidence](docs/hw3/SIX_STEP_ITERATION.md).
Ручні gates наведено у checklist; push/PR/submission на цьому кроці не виконуються.

## Збережена історія HW1/HW2

[Оригінальний README byte-for-byte](docs/history/HW1_HW2_README_ae1a3b55.md),
[оригінальний combined REPORT](docs/history/HW1_HW2_REPORT_ae1a3b55.md),
[історичні root-relative links на початковому commit](https://github.com/Born2BeGreeN/r_d_course_DM_Assistant/tree/ae1a3b55bdb37dd60694add67cc3e767e3f62ac3).
Нижче — історичні команди й результати; вони не є поточним описом HW3.

# Adventure Assistant — Homework 1

Помічник Dungeon Master для вилучення фактів із RPG-пригод у JSON-картки. Реалізовано тільки **Structured Extraction Service**: спільна Pydantic schema, OpenAI/Ollama adapters, bounded retry/repair pipeline та offline evaluation. RAG, UI, deployment, агенти й fine-tuning — наступні milestones.

Збережений експеримент від 01.11.2026: **240 records, 229 schema-valid, 11 failed**, усі вісім combinations мають 30 attempted, missing/skipped=0. V1 120 records використано повторно, виконано 120 v2; failures збережено. [REPORT.md](docs/history/HW1_HW2_REPORT_ae1a3b55.md) містить eight-row і per-field таблиці, source-backed помилки та обґрунтований експериментальний вибір. [Mentor audit](docs/HW1_AUDIT.md) і [submission checklist](docs/SUBMISSION_CHECKLIST.md) відокремлюють завершене evidence від відкритих питань.

## Передумови

- **Python 3.12**: саме `>=3.12,<3.13` за [pyproject.toml](pyproject.toml), `.python-version` = 3.12. Курс допускає 3.11+, цей проєкт свідомо pin-ить 3.12.
- `uv`; інтернет потрібен для першого встановлення Python/packages. [Офіційні способи встановлення uv](https://docs.astral.sh/uv/getting-started/installation/).
- Для **offline review** достатньо saved texts, labels, manifests, snapshot, schema/prompts і двох saved run directories. API key, Ollama, PDF та extraction cache не потрібні.
- Для **online run** потрібні OpenAI API credentials, доступ саме до configured model, локальний Ollama із configured model та бюджет. Збережені успішні live calls підтверджують стан на 01.11.2026; сьогоднішню доступність provider/service audit не перевіряє live-запитом.
- Оригінальні 40 PDF у `data/raw/` потрібні для повторного pypdf extraction і повної перевірки source provenance. Вони ігноруються Git; права на передачу матеріалів перевіряє власник корпусу.

## Setup: Windows PowerShell

Виконуйте команди з кореня репозиторію. Якщо uv ще не встановлено й Python/pip доступні:

```powershell
python -m pip install uv
```

Після встановлення uv:

```powershell
uv python install 3.12
uv sync --locked
uv run --locked python --version
```

`uv sync --locked` встановлює locked dependencies та pytest у `.venv`, без пакування проєкту (`package=false`). `uv.lock` не оновлюйте для повторного аналізу. У цьому workspace доступний локальний launcher `.\.tools\bin\uv.exe`; його можна підставити замість `uv`. Каталоги `.tools/`, `.venv/` і caches не є частиною submission. PowerShell ExecutionPolicy змінювати не потрібно.

Audit 02.11.2026 перевірив поточне середовище через `uv sync --locked --offline --dry-run`: змін не потрібно. Це не заявляє про перевірене встановлення на чистій ОС.

### Локальні credentials

```powershell
if (-not (Test-Path .env)) { Copy-Item .env.example .env }
```

Відредагуйте `.env` локально; ключі не додавайте в Git, чат або logs. [`.env.example`](.env.example) містить порожній `OPENAI_API_KEY` та несекретні defaults.

| Змінна | Призначення |
|---|---|
| `OPENAI_API_KEY` | Тільки ваш provider key, потрібний для OpenAI online calls |
| `PROVIDER_MODEL` | `gpt-4o-mini` у saved experiment; інший model ID без reviewed pricing profile відхиляється |
| `LOCAL_MODEL` | `qwen3-hw4-instruct:4b` |
| `OLLAMA_BASE_URL` | `http://localhost:11434`; adapter допускає лише loopback service |

Environment values мають пріоритет над `.env`. **Sampling A/B, context size, timeouts, retry/repair limits та output cap основного CLI беруться з [config.json](config.json)**. `LOCAL_TIMEOUT_S`, `LOCAL_TEMPERATURE`, `LOCAL_TOP_P`, `OLLAMA_CONTEXT_SIZE` та `LOCAL_MAX_OUTPUT_TOKENS` у `.env.example` налаштовують standalone local smoke; вони не перевизначають основну A/B матрицю.

### Ollama / model setup — тільки для online роботи

Встановіть [Ollama для Windows](https://ollama.com/download/windows); після цього відкрийте новий PowerShell. [Офіційний CLI reference](https://docs.ollama.com/cli).

```powershell
ollama --version
ollama list
ollama pull qwen3:4b-instruct-2507-q4_K_M
ollama create qwen3-hw4-instruct:4b -f prompts/hw4/ollama/qwen3_instruct_nothink_v1.Modelfile
ollama show qwen3-hw4-instruct:4b
```

Якщо фоновий застосунок не запустив service, в окремому терміналі:

```powershell
ollama serve
```

Не запускайте другий server на зайнятому port. `pull/show` не є extraction benchmark. Digest/version/context нового service можуть відрізнятися від saved experiment; такі measurements не можна автоматично змішувати. Cloud model або інша більша модель не підставляється. [OLLAMA_ADAPTER.md](docs/OLLAMA_ADAPTER.md) містить API contract і історичні smoke reports.

## Перевірки без model calls

```powershell
uv run --locked python -m pytest -q
uv run --locked python scripts/validate_golden.py validate
uv run --locked python main.py --dry-run
```

Dry-run перевіряє frozen artifacts, review gate, settings/prompts/pricing і recorded budget; показує **240 planned initial executions**, не створює generation results і не перевіряє network readiness. Model generation calls=0. За відсутньої передумови матриця не зменшується автоматично.

Для повного source audit, якщо локально є PDF:

```powershell
uv run --locked python scripts/prepare_data.py validate --manifest data/ocr_revisions/windows-v1/manifest.jsonl
```

Цей validator перевіряє оригінальні PDF hashes, а за доступного extraction cache — відповідність source pages/slices. Відсутній PDF тут є помилкою provenance validation; він не потрібен offline evaluator-у для вже frozen inputs.

## Дійсний однокомандний online run після setup

```powershell
uv run python main.py
```

**Це реальні generation calls**, включно з платним OpenAI API. Команда створює новий unique run ID і запускає послідовно всі **30 × OpenAI/Ollama × v1/v2 × A/B = 240 initial executions**, із максимум чотирма attempts на text/configuration. На audit-кроці цю команду не запускали; збережена complete matrix реально виконана двома run selectors із reuse v1, а не новим повним bare-command benchmark.

Для вже збережених результатів використовуйте offline analysis нижче: повторні model calls заради нових timestamps не потрібні. Selectors: `--provider openai|ollama|all`, `--prompt v1|v2|all`, `--sampling A|B|all`, повторюваний `--text EXACT_TEXT_ID`, `--config`, `--run-id`. Без selectors — вся матриця.

`--resume RUN_ID` вимагає тієї самої повної identity та **тих самих selectors**. Наприклад, saved v2 run має selector `--prompt v2`. Зміна source/schema/prompt/settings/runtime/dependencies блокує reuse; terminal failed records теж зберігаються. Partial/in-flight attempts і stale lock потребують reconciliation, а не автоматичного повтору. За неверифікованих credentials/global config/quota/budget batch зупиняється.

### Очікувані outputs

| Шлях | Зміст |
|---|---|
| `results/runs/<run_id>/run.json` | Повний protocol, planned jobs, model/runtime/code/config/snapshot hashes |
| `jobs/<job_id>/attempt_*.intent.json` | Durable intent/reservation, stage, request hashes, timeout |
| `attempt_*.response.json` | Raw response/usage/error **до** validation |
| `attempt_*.validation.json` | Schema result і errors, якщо відповідь дійшла до validation |
| `result.json` + `result.sha256` | Final card/null, attempts, first/final validity, retries/repair counts, latency, usage/cost |
| `summary_*.json` | Batch outcomes, stopped flag, cumulative accounted cost |
| `results/budget.sqlite3` | Спільний cumulative homework ledger; не видаляти для «нового» ліміту |
| `results/evaluations/<unique_id>/` | Offline summary JSON/Markdown, `field_metrics.csv`, `disagreements.jsonl` |

Exit 0 означає успішні selected executions. Nonzero може означати preflight/budget blocker **або** terminal extraction failures після проходження всіх jobs: перевіряйте `record_count`, `stopped`, missing/skipped. Історичні результати не перезаписуються. Докладний [pipeline contract](docs/PIPELINE.md).

## Offline evaluation для ментора

```powershell
uv run --locked python -m src.evaluate --run results/runs/hw1_baseline_20261101_v1_ab --run results/runs/hw1_final_20261101_v2_ab
```

Команда читає 120 v1 + 120 v2 records, нічого не генерує й створює новий evaluation directory. Можна додати `--output results/evaluations/NEW_UNIQUE_NAME`; наявний output не перезаписується. `--run` потрібно повторити для кожного disjoint compatible run. Змішування несумісних protocols або overlapping repeated executions відхиляється, а не вибирається найкраща відповідь.

[Saved final evaluation](results/evaluations/hw1_final_20261101/summary.json) і [audit re-evaluation](results/evaluations/mentor_audit_20261102/summary.json) дають ті самі вісім metric rows. [64 field rows CSV](results/evaluations/hw1_final_20261101/field_metrics.csv) та [disagreements](results/evaluations/hw1_final_20261101/disagreements.jsonl) мають сталі denominators 10 golden / 30 texts, включно з failures. [Правила evaluator](docs/EVALUATION.md) описують exact matching та percentile type 7. На audit перевірено також isolated копію без `.env`, PDF, extraction cache і ledger, із заблокованими sockets; використано наявний Python environment, не чисту ОС.

## Dataset provenance і golden labels

[Inventory](data/preparation_inventory.json): 40 наданих PDF / 680 сторінок. [Active descriptor](data/active_dataset.json) указує на [manifest OCR revision](data/ocr_revisions/windows-v1/manifest.jsonl): 30 inputs, 30 document IDs, 27 adventure groups, splits **10 golden / 3 development / 17 corpus**. 12 inputs — увесь text layer PDF, 6 — завершений narrative section, 12 — інші контекстні сцени/розділи. Фрагменти не названо незалежними PDF. Pypdf читає text layer, не OCR; прийняті 20 OCR lines змінили тільки один corpus input. Повні [preparation](docs/DATA_PREPARATION.md) та [OCR reports](docs/OCR_FALLBACK.md) містять відомі дефекти й unresolved pages.

[Reviewed status](data/annotation_status.json) містить 10 labels із reviewer Roman; [frozen snapshot](data/evaluation_snapshots/hw1_2026-10-31_b69c493a71b2/snapshot.json) фіксує exact input/schema/guide/annotation hashes. `prepared_not_evaluation_frozen` у старому active pointer — історичний статус підготовки, не підстава ігнорувати наступний frozen snapshot. Source URL невідомі; author metadata/publication notices не доводять права перепоширення.

Відомий semantic review gap: п'ять golden hooks довші за guide limit 40 слів. Не змінюйте labels, guide або schema для поліпшення метрик. Після узгодженого виправлення потрібні новий snapshot і переоцінювання; за змінених input/schema/prompt/measurement policy — окремі сумісні reruns. Source facts, відсутні у finalized OCR/text, не домислюються. [Annotation guide](docs/ANNOTATION_GUIDE.md), [manual workflow](docs/MANUAL_ANNOTATION.md).

## Бюджет, secrets і точні bytes

Збережений cumulative tariff estimate на завершення експерименту **$0.1356978**, залишок homework cap **$4.8643022**. Matrix estimate **$0.1352460**; paid-provider attempts разом зі smoke — 121. Local API $0, actual provider invoice/free-quota charges і hardware/energy cost невідомі. Ціни в config — snapshot 01.11.2026, не сьогоднішня гарантія. Перед майбутніми live calls звірте доступність і тариф; automatic model substitution немає. Ledger reserves консервативну суму до виклику, unknown usage не вважає нульовою external charge; application estimates не гарантують final bill.

[`.gitignore`](.gitignore) виключає `.env`, secret-bearing environment variants, `.venv`, `.tools`, caches, `data/raw`, `data/extracted`, `data/ocr`; `.env.example`, selected texts, labels/manifests і genuine results trackable. [`.gitattributes`](.gitattributes) **вимикає line-ending conversion**, бо frozen hashes та mixed LF/CRLF мають залишатися побайтово точними. Не запускайте renormalization поверх frozen artifacts.

Пакет для публікації не включає оригінальні PDF, проміжні extraction files, справжні environment files і сторонні зміни workspace. Legacy PDF, уже наявні в Git history, залишаються без змін: ignore rules не видаляють історичні файли. Перед передачею перевірте [submission checklist](docs/SUBMISSION_CHECKLIST.md).

## Troubleshooting

| Симптом | Дія |
|---|---|
| `uv` не знайдено | Встановіть uv, відкрийте новий shell; у цьому workspace є `.\.tools\bin\uv.exe`. Не змінюйте ExecutionPolicy |
| `PermissionError` у pytest TEMP/cache | Використайте новий workspace-local basetemp за командою нижче; не змінюйте ACL/security settings |
| Missing `.env` / `OPENAI_API_KEY` | Offline evaluation ключа не потребує; для online налаштуйте локальний `.env`, не друкуйте key |
| Ollama connection refused / model missing | Запустіть service і перевірте `ollama list` і створіть локальний alias за інструкцією вище; інша модель не підставляється |
| Frozen hash / CRLF mismatch | Перевірте `.gitattributes` і точні source bytes; відновлюйте авторизовану frozen revision, не переписуйте hashes/stamps для обходу gate |
| Golden gate не проходить | Читайте конкретний path/error; current labels не auto-repair. Blank/pending templates не є golden |
| `active.lock` / partial job | Спочатку перевірте, чи процес завершився, і raw intents/ledger. Не видаляйте evidence та не повторюйте unknown paid calls автоматично |
| Context/output limit / timeout | Збережіть failure. Нові context/output/timeout settings — інший protocol; не підмішуйте його до final comparison |
| Budget exhausted / unknown history | Звірте ledger/raw attempts і external spend; не видаляйте history й не підвищуйте homework cap понад $5 |
| Re-evaluation output already exists | Задайте новий `--output` або опустіть його; історичні results лишаються незмінними |

Перевірений обхід Windows pytest TEMP/cache ACL failure:

```powershell
$mentorTestBase = Join-Path $PWD ('.tools/pytest_mentor_' + [guid]::NewGuid().ToString('N'))
uv run --locked python -m pytest -q -p no:cacheprovider --basetemp $mentorTestBase
```

Basetemp має бути новим спеціальним test directory: pytest може очищати його. Не вказуйте там project/data/results directory.

## Структура і review entry points

| Шлях | Призначення |
|---|---|
| `src/schema.py`, `src/providers.py`, `src/ollama.py` | Shared schema/contract і adapters |
| `src/pipeline.py`, `src/budget.py`, `main.py`, `config.json` | Execution, retries/repair, persistence, cumulative budget і CLI |
| `src/evaluate.py`, `tests/` | Offline scoring і synthetic/mocked regression checks |
| `prompts/v1.txt`, `prompts/v2.txt`, `prompts/repair_v1.txt` | Дві extraction versions та fixed repair; evidence у changelog |
| `data/`, `results/` | Provenance, frozen labels/inputs, historical raw measurements і derived evaluations |
| `REPORT.md`, `docs/HW1_AUDIT.md`, `docs/SUBMISSION_CHECKLIST.md` | Результати, requirement status і підготовка до передачі |

Звіти старих етапів у `docs/PROGRESS.md` зберігають історичні pending/blocked counts; для фактичного final state використовуйте REPORT, frozen snapshot, raw run headers та mentor audit.


## Homework 2 · ingestion і поділ на чанки

Відтворення з кореня репозиторію після setup

```powershell
uv sync --project hw2 --locked
uv run --project hw2 --locked python -m hw2.sources --fetch --require-gate
uv run --project hw2 --locked python -m hw2.ingest --fetch-tokenizer
uv run --project hw2 --locked python -m hw2.ingest --verify
```

Збірка обробляє 30 approved PDF і дві локальні HTML-нотатки. Власник репозиторію схвалив обидва HTML версії 1.0 для публічного HW2 24.11.2026. Підтвердження зафіксовано разом із SHA-256 у sources.jsonl, їхні чанки мають public_index_eligible=true. 30 PDF HW1 з непідтвердженими правами та два Markdown-документи виключено з цього PDF/HTML-кроку з явною причиною у звіті. Для вибраних публічних PDF відповідної перевіреної OCR-ревізії HW1 немає. Використано сумісні маркери [PDF_PAGE=N], екстракцію повних файлів, нумерацію фізичних сторінок від 1.

[manifest.jsonl](data/hw2/manifest.jsonl) містить нормалізований текст, блоки, координати PDF, вилучені повторні колонтитули, статуси та попередження. [chunks.jsonl](data/hw2/chunks.jsonl) містить 943 чанки з document_id, adventure_group, locator, title, version/date, sections/anchor, pages, raw_sha256 і normalized_sha256. start/end — індекси Unicode-символів у normalized_text, початок включено, кінець виключено. Fallback-розділи позначено fallback_section=true. Дедуплікація працює за SHA-256 нормалізованого документа, alias_of зберігає зв’язок із канонічним документом.

HTML зберігає порядок заголовків, абзаців, елементів списків і таблиць. Кожен рядок таблиці повторює відповідні заголовки колонок. Навігацію, стилі, скрипти та footer вилучено. PDF використовує текстові блоки й координати PyMuPDF у native content order. Виявлення заголовків за розміром шрифту та регістром евристичне. Порядок колонок і зв’язки PDF-таблиць потребують перегляду й мають явні flags. Розріджені сторінки та нечитабельні символи також позначаються. Карти залишаються в оригінальних PDF. Нормалізація застосовує NFC, пробіли й з’єднання розриву слова за soft hyphen. Звичайні дефіси збережено через неоднозначність.

Токенізатор intfloat/multilingual-e5-small зафіксовано ревізією 614241f622f53c4eeff9890bdc4f31cfecc418b3 та SHA-256 у data/hw2/tokenizer/lock.json. Файли токенізатора завантажуються окремо, ваги моделі для цього кроку не потрібні. Довжини включають passage: і спеціальні токени. Ліміт із sentence_bert_config.json — 512. Ціль вікна — 300, перекриття — 40 токенів. Перевищень ліміту — 0.

| Джерело | Fixed, чанки | Section, чанки | Fixed, середня/максимальна довжина | Section, середня/максимальна довжина | Цілі блоки fixed / section |
|---|---:|---:|---|---|---|
| Nell Vey, HTML | 2 | 6 | 287 / 292 | 91.7 / 159 | 15 / 15 |
| Borrowed Echo Booth, HTML | 3 | 7 | 255.3 / 292 | 100.3 / 208 | 18 / 19 |
| At the Hour of Death, PDF | 13 | 29 | 276.6 / 292 | 109.7 / 266 | 57 / 66 |

Залишено section-v1. На 32 джерелах він дає 943 чанки та 3144 цілком доступні в одному чанку блоки проти 351 чанка і 2998 блоків у fixed. Fixed розрізає один заголовок Borrowed Echo Booth, а в At the Hour of Death — один елемент списку й 13 абзаців. Section зберігає всі ці блоки. Ці вимірювання описують структурні межі, семантична оцінка розривів фактів потребує окремої ручної розмітки. Короткі секції збільшують кількість чанків. Довгі блоки отримують токенові вікна, решта пакується за межами розділу й сторінки.

[Повне порівняння](results/hw2/chunking_comparison.json) містить мінімальну, середню та максимальну довжину, розрізані блоки за типом і цитованість для кожного документа. Команда --verify перевірила точний round-trip усіх 943 цитат за offsets, унікальність chunk_id, відповідність збереженим артефактам і побайтову стабільність повторної збірки. Додатково перевірено HTML-навігацію, anchors, списки, зв’язки заголовків таблиці з рядками, soft-hyphen і ліміт токенізатора.


### HW2: локальна відповідь · 26.11.2026

Після [налаштування](docs/HW2_ANSWER.md) працює `uv run --project hw2 --locked python -m hw2 demo`.
Обрана hybrid_rerank (20 → 5), точний packed context, локальний `qwen3-hw4-instruct:4b` через OllamaProvider. Окрема RAG-схема повертає answered/insufficient_evidence; citations формує код зі збережених метаданих. CLI question підтримує document/adventure/source/version scopes.

Факти пілоту — короткі дослівні витяги мовою джерела, оформлення та відмова українською. Це обмеження запроваджено після реальної помилки перекладу, яку пропустив суддя: [prompt changelog](prompts/hw2/RAG_CHANGELOG.md). Семантичний виклик перевіряє підтримку й релевантність; substring не є доказом. Evidence cap 2000 за консервативною UTF-8 byte upper bound, вікно 8192, резерв виходу 768. Журнали містять точні IDs, skips, payload та фактичне usage. Платних викликів немає; фінальна якість RAG ще не оцінена.

### HW2: кандидати held-out answer test

[20 кандидатів і ручний перегляд](evals/hw2/answers/README.md): 12 звичайних, 4 пастки та 4 запитання без відповіді. Усі ans01–ans20 pending. Версійна пастка ans16 додатково потребує схвалення нових авторських DM-нотаток та окремого оновлення corpus/index. Валідатор і перевірки ізоляції gold працюють офлайн; freeze і фінальний прогін ще не виконані.


<a id="hw2-quickstart"></a>

## Homework 2 — quickstart і підсумок 30.11.2026

Цей розділ описує **чинний HW2**; попередні HW2 pending-нотатки вище — історія. HW1-команди й результати збережено: старий extraction launcher знаходиться в розділі [«Дійсний однокомандний online run після setup»](#дійсний-однокомандний-online-run-після-setup). Не запускайте bare `main.py` для RAG — він належить старому платному/локальному extraction experiment.

### Setup та одна команда demo

Потрібні Python 3.12, uv, інтернет для першого отримання public inputs/weights і локальний Ollama **0.40.13**. HW2 має незалежний `hw2/uv.lock`; root lock/workspace не змінюється. Для відтворення всі reviewed HW2 файли мають бути у checkout; [передумови публікації](docs/HW2_SUBMISSION.md).

```powershell
uv sync --project hw2 --locked
uv run --project hw2 --locked python -m evals.hw2.ci prepare
```

`prepare` отримує approved publisher PDFs/tokenizer/ONNX weights, перевіряє SHA-256, source/chunk mappings, approvals/freeze, будує або завантажує тільки сумісний Qdrant/BM25 index. Missing inputs/labels/невідповідний hash — помилка, не fallback на старий corpus.

Запустіть **локальний** Ollama (`ollama serve` в окремому терміналі, якщо service ще не працює), потім:

```powershell
ollama pull qwen3:4b-instruct-2507-q4_K_M
ollama create qwen3-hw4-instruct:4b -f prompts/hw4/ollama/qwen3_instruct_nothink_v1.Modelfile
uv run --project hw2 --locked python -m evals.hw2.ci profile
```

Поточна перевірка HW2 вимагає Ollama 0.40.21 та digest локального alias `6eff52c679b27994bd99695fa11a2b52f0c49d24fc6953e790447fde6b9f1109` для генератора й судді. Інший тег/байти не замінюються автоматично. Не потрібні платні API keys. Для чистого Linux/Docker runner є [точна команда і pinned image](docs/HW2_CI.md).

**Одна перевірена команда з кореня після setup:**

```powershell
uv run --project hw2 --locked python -m hw2 demo
```

Локально 30.11.2026 отримано `answered`: “The square beside the ledger entry means freight”, чанк `chunk_c347c9b872119b746e2e133b`; [реальний demo log](results/hw2/answers/20261130T161743Z_bedd7789.json). Цитата веде до авторської DM-нотатки Nell Vey, `The second-bell crossing`, HTML `#second-bell-crossing`. Demo не гарантує правильності довільного питання: held-out gate наразі **incomplete / below threshold**. Якщо `uv` не у PATH, у цьому Windows workspace використайте `.\.tools\bin\uv.exe`.

### Корпус, acquisition і provenance

[sources.jsonl](data/hw2/sources.jsonl) містить source type, locator, SHA-256, title, logical document_id, adventure_group, version/date та докази publication/reproduction status. 30 перевірених повних publisher PDFs отримуються із зафіксованих URL через `python -m hw2.sources --fetch --require-gate`; downloader звіряє bytes. Чотири approved HTML-файли представляють три логічні авторські нотатки, оскільки Lantern Quay 1.0/2.0 — одна нотатка з двома редакціями. Разом індексуються **33 логічні документи / 34 редакції / 949 чанків**. Дві Markdown позиції inventory не індексуються в цьому PDF/HTML кроці. [Coverage](results/hw2/corpus_v2_20261129/source_coverage.json).

HTML створено з допомогою AI та переглянуто власником, а не знайдено як незалежні офіційні документи. Авторські схвалення прив’язані до raw hashes; старий напис pending усередині frozen Lantern HTML історичний. Невідомі URL/ліцензії не вигадуються. HW1 excerpts і extraction predictions не є source truth; старі PDFs з невизначеними правами виключені з public HW2, не видалені та не перепубліковані цим кроком.

### Chunking: вимірювання та вибір

Заморожені [manifest](data/hw2/manifest.jsonl) і [chunks](data/hw2/chunks.jsonl) зберігають offsets normalized text, raw/normalized hashes, stable IDs, PDF pages від 1 або HTML anchors, title, section/fallback label, document/version/group. Повторна збірка й citation round-trip перевірені; дедуплікація normalized hashes з alias trail, не raw hash під виглядом normalized. Списки/таблиці/заголовки не відновлюються здогадками; ambiguity flags зберігаються.

Початкові fixed windows ~300 tokens / overlap 40 порівняно із section/room-first та windows лише для oversized sections. [Повне вимірювання `corpus_v2_20261129`](results/hw2/corpus_v2_20261129/chunking_comparison.json):

| Реальне джерело | Fixed: чанків; min/mean/max tokens | Section: чанків; min/mean/max tokens | Розірвані blocks fixed → section |
|---|---|---|---|
| Nell Vey, HTML | 2; 282/287/292 | 6; 15/91,67/159 | 2 paragraphs → 0 |
| Borrowed Echo Booth, HTML | 3; 182/255,33/292 | 7; 15/100,29/208 | 1 heading + 2 paragraphs → 0 |
| trilemma_56, PDF | 12; 97/275,75/292 | 61; 5/50,23/293 | 1 heading + 3 list items + 13 paragraphs → 0 |

Обидві політики мають citable offsets/round-trip і нуль перевищень embedding limit 512. Обрано **section-v1**, бо зберігає room/section boundaries та complete blocks (для trilemma_56 117/117 проти 112/117). Це структурне обґрунтування, не доказ кращої answer accuracy: section policy створює багато коротких чанків, більший metadata overhead і може погіршувати packing. Порівняння не рахує split facts як незалежні документи.

### Пошук і питання зі scope

CPU embeddings: `intfloat/multilingual-e5-small@614241f622f53c4eeff9890bdc4f31cfecc418b3`, `query: ` і `passage: `, без silent truncation. Embedded Qdrant persistent vectors + BM25, RRF і справжній multilingual CrossEncoder `cross-encoder/mmarco-mMiniLMv2-L12-H384-v1@1427fd652930e4ba29e8149678df786c240d8825`. Обраний hybrid_rerank: candidate pool 20, top 5; [strategy/index fingerprint](results/hw2/corpus_v2_20261129/selected_strategy.json). Cache/weights/index binaries не входять до Git.

```powershell
uv run --project hw2 --locked python -m hw2 question "Що означає квадратна позначка в журналі Nell Vey?" --document-id dm_redwater_nell_vey --version 1.0
uv run --project hw2 --locked python -m hw2 question "Що відомо про Nell Vey?" --adventure-group pdf_ed1f6f3fe3a8590a550a --source-type html
```

Значення group потрібно звірити з manifest: невідомий scope повертає порожні matches без розширення. Для конкретної нотатки/епізоду використовуйте `document-id`, а не лише спільну group. Explicit version має пріоритет; default current потребує явного supersession metadata. Answerer використовує тільки реально packed chunks, розкриває metadata цитат у коді й повертає українську відмову за браком evidence. Runtime JSON не приймає expected answers/manual labels.

### Evals і поточний статус

Поточний HW2 використовує `qwen3-hw4-instruct:4b` для відповідей і судді. [Результати Qwen3 за протоколом v5](REPORT.md#hw2-qwen3).

```powershell
uv run --project hw2 --locked python -m evals.hw2.e2e
```

Це справжній локальний retrieval → packing → generation → deterministic scoring → calibrated judge → threshold gate для 20 reviewed held-out questions; не offline replay. Exit 0 — pass, 1 — quality failure, 2 — incomplete/помилки. Не повторюйте `--freeze`: reviewed freeze вже створено. [12 retrieval labels](evals/hw2/retrieval/questions.jsonl), [20 answer labels](evals/hw2/answers/candidates.jsonl), [calibration verdicts](evals/hw2/judge_calibration/human_reviews.json).

Фактичний [run 20261130T095555Z_414dbecb](results/hw2/e2e_v2/20261130T095555Z_414dbecb/report.json): 20 generation records, 19/20 scoring, binary quality 7/20, facts 2/19, coverage 3/15, faithfulness 1/6 assessed claims; 3 answer errors та 1 judge error. Retrieval required-fact recall 18/19 не означає таку саму якість відповіді. Calibration agreement 12/14 — tuning на тому самому наборі; answerer і judge спільні, qwen2.5:3b. [REPORT](docs/history/HW1_HW2_REPORT_ae1a3b55.md#hw2-report) містить знаменники й п’ять фактичних помилок.

[CI workflow](.github/workflows/hw2-evals.yml) використовує ті самі реальні evals, read-only permissions, bounded timeouts і failure artifacts; **remote run 46543571118: failure / grade_failed / exit 1**, 20/20 scored, execution errors 0; [метрики й докази](docs/HW2_REMOTE_RUNS.md). [CI instructions](docs/HW2_CI.md), [submission checklist і git-команди](docs/HW2_SUBMISSION.md).

HW2 — local-only: зовнішня API-плата $0, compute має невиміряну вартість. Платного answer profile не вимірювали, тому немає обґрунтованої ціни за 1000 paid questions. HW1 gpt-4o-mini extraction result/cost не є RAG benchmark.

**Оновлення 01.12.2026:** поточний runtime — answer_v8, freeze/protocol v4. На тих самих 14 development/calibration запитаннях exact fact matches зросли з 2/19 до 7/19, answerable coverage — з 5/12 до 8/12; негативні контролі 2/2, execution errors 0. Реальне `uv run --project hw2 --locked python -m hw2 demo` пройшло з цитатою. Gold і thresholds незмінні. Remote held-out v4 завершено: 20/20 scored, 0 execution errors, шість quality failures; judge залишається ненадійним. [Актуальний remote звіт](docs/HW2_REMOTE_RUNS.md). [Повні порівняння, команди, регресії та обмеження](docs/HW2_PACKING_COMPLETENESS.md). Історичні результати вище збережено.

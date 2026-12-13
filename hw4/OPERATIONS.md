# Як перевірити операторський доступ до HW4 у Windows

**Який ключ потрібен?** Для `HW4_OPERATOR_API_KEY` ви створюєте власний випадковий ключ для цього локального Adventure Assistant. Його не потрібно отримувати в Ollama, OpenAI чи Docker. У кроці 2 PowerShell сам створить 32 випадкові байти, перетворить їх на рядок і збереже за допомогою Windows DPAPI. Цей рядок і є вашим операторським ключем. Нічого придумувати, переписувати чи вставляти вручну не потрібно.

**Як зрозуміти, що все працює?** У кроці 5 запит до `/metrics` з операторським ключем поверне **200**, а з вашим звичайним ключем Adventure Assistant — **403**. Перевірка читає метрики без генерації відповіді моделлю.

Відкрийте **два вікна Windows PowerShell** під одним користувачем Windows. Назвемо їх **A — сервер** і **B — перевірка**. Для основної перевірки виконайте кроки 1–5 по черзі. Усі команди наведено нижче.

## 1. В обох вікнах відкрийте проєкт

Скопіюйте цей блок спочатку у **A**, потім у **B**. Функція читає ключ із зашифрованого файлу в пам’ять поточного вікна.

```powershell
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath 'C:\PROJECTS\r_d_course_DM_assistant\.worktrees\hw4-production-api'

$operatorFile = '.\hw4\runtime\operator-api-key.dpapi'
$publicFile = '.\hw4\runtime\local-api-key.dpapi'

function Read-Hw4Key($file) {
    $encrypted = (Get-Content -LiteralPath $file -Raw -Encoding UTF8).Trim()
    $secure = ConvertTo-SecureString -String $encrypted
    try {
        return [System.Net.NetworkCredential]::new('', $secure).Password
    } finally {
        $secure.Dispose()
    }
}
```

Викликайте `Read-Hw4Key` з присвоєнням у змінну, як показано нижче. Самостійний виклик функції виведе ключ на екран.

## 2. У вікні A створіть або завантажте операторський ключ

При першому запуску блок створить файл **`hw4\runtime\operator-api-key.dpapi`**. Під час наступних запусків він завантажить із цього файлу той самий ключ. Поруч уже є **`local-api-key.dpapi`** з вашим звичайним ключем для запитів до API.

```powershell
if (-not (Test-Path -LiteralPath $operatorFile)) {
    $null = New-Item -ItemType Directory -Path '.\hw4\runtime' -Force
    $bytes = New-Object byte[] 32
    $rng = [System.Security.Cryptography.RandomNumberGenerator]::Create()
    try { $rng.GetBytes($bytes) } finally { $rng.Dispose() }

    $secure = ConvertTo-SecureString -String ([Convert]::ToBase64String($bytes)) -AsPlainText -Force
    try {
        ConvertFrom-SecureString -SecureString $secure | Out-File -LiteralPath $operatorFile -Encoding ascii -NoClobber
    } finally {
        $secure.Dispose()
        [Array]::Clear($bytes, 0, $bytes.Length)
    }
}
$env:HW4_OPERATOR_API_KEY = Read-Hw4Key $operatorFile
if ([string]::IsNullOrWhiteSpace($env:HW4_OPERATOR_API_KEY)) { throw 'Operator key is empty' }
'Operator key ready'
```

**Очікуйте `Operator key ready`.** Рядок `$env:HW4_OPERATOR_API_KEY = Read-Hw4Key $operatorFile` передає розшифрований секрет у змінну середовища цього PowerShell. Запущений із нього сервер успадкує її. Файл із зашифрованою копією виключено з Git.

## 3. У вікні A надайте цьому ключу право читати метрики

API читає права під час запуску з **`HW4_API_KEYS_JSON`**. Скопіюйте весь блок. Він додає дозвіл `can_observe` для оператора, зберігає налаштовані в цьому вікні ключі й підключає ваш звичайний ключ. Якщо ви використовуєте окремий ключ підтвердження записів, запускайте цей крок у вікні з його чинною конфігурацією.

```powershell
if (-not $env:HW4_LOCAL_API_KEY) {
    $env:HW4_LOCAL_API_KEY = Read-Hw4Key $publicFile
}
if ($env:HW4_OPERATOR_API_KEY -eq $env:HW4_LOCAL_API_KEY -or
    $env:HW4_OPERATOR_API_KEY -eq $env:HW4_HUMAN_API_KEY) {
    throw 'The operator key must be separate from public and confirmation keys'
}

$grants = [System.Collections.Generic.Dictionary[string,object]]::new([StringComparer]::Ordinal)
if ($env:HW4_API_KEYS_JSON) {
    try {
        $existing = ConvertFrom-Json -InputObject $env:HW4_API_KEYS_JSON
        foreach ($entry in $existing.PSObject.Properties) { $grants.Add($entry.Name, $entry.Value) }
    } catch { throw 'Cannot read existing server grants' }
}
if (-not $grants.ContainsKey($env:HW4_LOCAL_API_KEY)) {
    $grants[$env:HW4_LOCAL_API_KEY] = @{ principal='public-demo'; campaigns=@() }
}
if ($env:HW4_HUMAN_API_KEY -and -not $grants.ContainsKey($env:HW4_HUMAN_API_KEY)) {
    $grants[$env:HW4_HUMAN_API_KEY] = @{ principal='local-dm'; campaigns=@('A'); can_confirm=$true }
}
if ($grants.ContainsKey($env:HW4_OPERATOR_API_KEY)) {
    if ($grants[$env:HW4_OPERATOR_API_KEY].can_observe -ne $true) { throw 'Operator key already has another role' }
} else {
    $grants[$env:HW4_OPERATOR_API_KEY] = @{ principal='local-ops'; campaigns=@(); can_observe=$true }
}
$env:HW4_API_KEYS_JSON = ConvertTo-Json -InputObject $grants -Depth 6 -Compress
'Operator grant ready'
```

**Очікуйте `Operator grant ready`.** Значення `HW4_API_KEYS_JSON` містить секрети. Для перевірки прав використайте HTTP-запит із кроку 5.

## 4. У вікні A запустіть Redis і API

Відкрийте **Docker Desktop** і дочекайтеся запуску рушія. Відкрийте **Ollama** з меню «Пуск». Якщо попередній HW4 API ще працює, дочекайтеся завершення його завдань і натисніть **Ctrl+C** у його серверному вікні. Для цієї черги запускайте один процес API.

```powershell
$env:HW4_OLLAMA_BASE_URL = 'http://127.0.0.1:11434'
$env:HW4_OLLAMA_MODEL = 'qwen3-hw4-instruct:4b'
$env:HW4_OLLAMA_CONTEXT = '4096'
$tags = Invoke-RestMethod -Uri "$env:HW4_OLLAMA_BASE_URL/api/tags" -TimeoutSec 10
if ($env:HW4_OLLAMA_MODEL -notin $tags.models.name) { throw 'Expected local Ollama model is missing' }

docker compose -f .\hw4\compose.redis.yml up -d --wait redis
if ($LASTEXITCODE -ne 0) { throw 'Redis startup failed' }
$binding = docker compose -f .\hw4\compose.redis.yml port redis 6379
if ($LASTEXITCODE -ne 0 -or $binding -notmatch '^127\.0\.0\.1:\d+$') { throw 'Redis port unavailable' }
$env:HW4_REDIS_URL = "redis://$binding/0"

& .\hw4\.venv\Scripts\python.exe -m uvicorn hw4.api:create_app --factory --workers 1 --no-access-log --host 127.0.0.1 --port 8000
```

**Очікуйте `Application startup complete` і `Uvicorn running on http://127.0.0.1:8000`.** Залиште **A** відкритим.

## 5. У вікні B перевірте доступ

**B** має власне середовище. Перший рядок завантажує в нього **той самий операторський ключ**, який сервер отримав у **A**. Скопіюйте блок у **B** після повідомлення про запуск сервера.

```powershell
$env:HW4_OPERATOR_API_KEY = Read-Hw4Key $operatorFile
$api = 'http://127.0.0.1:8000'
$operatorHeaders = @{ 'X-API-Key' = $env:HW4_OPERATOR_API_KEY }

(Invoke-RestMethod -Uri "$api/healthz" -TimeoutSec 10).status
$response = Invoke-WebRequest -UseBasicParsing -Uri "$api/metrics" -Headers $operatorHeaders -TimeoutSec 10
"Operator HTTP $($response.StatusCode)"
$metrics = $response.Content | ConvertFrom-Json
$metrics.saturation | Format-List
```

**Успіх — `ok`, потім `Operator HTTP 200` і поля `queue_depth`, `queue_limit`, `model_attempts_active`.** Нулі для порожньої черги та простою моделі нормальні. Повний знімок доступний командою `$metrics | ConvertTo-Json -Depth 8`. Для свіжого знімка повторіть цей блок.

Щоб перевірити межу доступу, виконайте ще один блок у **B**. Він покаже лише статуси.

```powershell
if (-not $env:HW4_LOCAL_API_KEY) { $env:HW4_LOCAL_API_KEY = Read-Hw4Key $publicFile }
function Get-MetricsStatus($headers) {
    try {
        return (Invoke-WebRequest -UseBasicParsing -Uri "$api/metrics" -Headers $headers -TimeoutSec 10).StatusCode
    } catch {
        if ($null -eq $_.Exception.Response) { throw }
        return [int]$_.Exception.Response.StatusCode
    }
}
"Public HTTP $(Get-MetricsStatus @{'X-API-Key'=$env:HW4_LOCAL_API_KEY})"
"Without key HTTP $(Get-MetricsStatus @{})"
```

**Очікуйте `Public HTTP 403` і `Without key HTTP 401`.** Якщо оператор отримав **401**, повторіть кроки 2–4 у **A** і крок 5 у **B**. Якщо отримав **403**, сервер розпізнав ключ без дозволу `can_observe=true`. Перевірте, яке вікно запустило API. Якщо виникла помилка розшифрування DPAPI, відкрийте обидва вікна під тим обліковим записом Windows, що створив файл. Для зупинки API натисніть **Ctrl+C** у **A**. Наступного разу повторіть ті самі кроки, і крок 2 завантажить збережений ключ.

## Якщо відсутнє середовище Python

Якщо PowerShell не знаходить `hw4\.venv\Scripts\python.exe`, відновіть середовища проєкту в **A** й повторіть крок 4.

```powershell
$uv = 'C:\PROJECTS\r_d_course_DM_assistant\.tools\bin\uv.exe'
if (-not (Test-Path -LiteralPath $uv)) { $uv = (Get-Command uv -ErrorAction Stop).Source }
foreach ($project in @('hw4', 'hw3', 'hw2')) {
    & $uv sync --project $project --locked
    if ($LASTEXITCODE -ne 0) { throw "Environment setup failed for $project" }
}
```

## Деградація та сповіщення

**Щоб побачити сповіщення зараз**, у **B** з кореня проєкту виконайте першу команду нижче. Це ізольована перевірка з тестовим провайдером і власною тимчасовою скринькою. Вона виводить `OK` і JSON з `alert_deliveries`, де є `firing` та `recovered`. Наступні дві команди потрібні, якщо хочете окремо перевірити порядок пошуку та отримати приклад наскрізної траси SSE. Для них потрібні встановлені локальні моделі пошуку й індекс HW2.

```powershell
.\hw4\.venv\Scripts\python.exe -m evals.hw4.operations_probe
.\hw2\.venv\Scripts\python.exe -m evals.hw4.search_timing_parity
.\hw4\.venv\Scripts\python.exe -m evals.hw4.search_trace --asgi
```

**Щоб стежити за скринькою працюючого API**, запустіть цей блок у **B**, поки **A** обслуговує запити. До першого інциденту вікно може бути порожнім. Цикл враховує ротацію файлу. **Ctrl+C у B** зупинить лише перегляд.

```powershell
$inbox = '.\hw4\runtime\observability\ops-inbox.jsonl'
$seen = @()
while ($true) {
    $rows = @(foreach ($file in @("$inbox.2", "$inbox.1", $inbox)) {
        if (Test-Path -LiteralPath $file) { Get-Content -LiteralPath $file -Encoding UTF8 -ErrorAction SilentlyContinue }
    })
    foreach ($row in $rows) { if ($row -and $row -notin $seen) { $row } }
    $seen = $rows
    Start-Sleep -Seconds 2
}
```

Три upstream timeout або 5xx за 60 секунд створюють один запис `firing` із посиланнями на траси. Перша дія чергового — перевірити готовність Ollama й навантаження. Для цього в **B** виконайте `(Invoke-RestMethod 'http://127.0.0.1:11434/api/tags').models.name`, потім повторіть крок 5 і перегляньте `model_attempts_active` та `queue_depth`. Після щонайменше 60 секунд без таких збоїв успішний виклик моделі створить `recovered`. Мінімальний інтервал між двома `firing` — 300 секунд. Скринька зберігає поточний файл до 256 KiB і дві попередні частини. Помилку запису видно в `alert.inbox_write_failures`.

| Що сталося | Що побачить клієнт |
|---|---|
| Мережевий таймаут провайдера або спостережений 5xx | JSON повертає 503, `trace_id` і `Retry-After` від 1 до 60 секунд, типово 5. Уже відкритий SSE завершується однією подією `error`. Прийняте завдання переходить у `failed` з початковою трасою. Шлюз завершує хід без повтору, платного перемикання чи запису помилки в кеш. |
| Локальний дедлайн, вичерпаний бюджет чи зайнятий пул | Дедлайн повертає 504, бюджет — 429, переповнення пулу — 503 `capacity_exhausted`. Для legacy OpenAI зберігається спостережений `openai_http_<status>`. Прихований транспортом HTTP-статус має значення `null`. |
| Втрачено підтвердження запису | Сервер перевіряє квитанцію точної операції. Власник отримує перевірені `operation_id` та `note_id`, або `unknown_write`, якщо результат залишився невизначеним. |

## Як читати метрики й траси після перевірки

| Поле | Що воно показує |
|---|---|
| `latency` | p50 і p95 за останніми 512 вимірами кожного маршруту й етапу. `gateway` охоплює HTTP до завершення передавання або розриву, `queue` — від enqueue до claim за годинником Redis, `job` — виконання після claim. |
| `traffic` | `requests` рахує HTTP-запити за маршрутом і результатом, `jobs` — завершені спроби воркера. Опитування статусу додає один HTTP-запит. |
| `errors` і `no_evidence` | `provider_429` і `gateway_429` мають окремі лічильники. Чисельник `no_evidence.fraction` рахує явну відсутність доказів після порожнього пошуку та брифи без обов’язкових джерел. Знаменник додає успішні відповіді з перевіреними цитатами, включно з кешованими. За нульового знаменника значення дорівнює `null`. |
| `saturation` | Активні запити, модельні спроби, слоти пошуку, глибина черги та їхні межі. `rate_window_attempts` включає спроби понад ліміт. `day_tokens_used_or_held` включає резерви. За недоступності Redis залежні від нього поля мають значення `null`, оператор зберігає доступ до інших метрик. |
| `usage` | Окремий облік кожної спроби моделі, виміряних вхідних і вихідних токенів та спроб з невідомою витратою. Зовнішня ціна локального Ollama становить 0 USD за правилом `ollama-local-external-charge-v1`. Вартість обладнання та ціна провайдера без тарифу залишаються невідомими. |

API генерує `X-Trace-ID` для кожного HTTP-запиту. У SSE цей ID є в подіях. Для job збережіть `trace_id` з HTTP 202. Він пов’язує постановку в чергу, роботу воркера та результат. Заголовок GET ідентифікує окреме опитування. JSON-рядки траси йдуть у stderr сервера. У пам’яті є останні 4096 span. Лічильники процесу починаються заново після перезапуску, дані черги та лімітів зберігаються в Redis.

У SSE `first_event` фіксує передачу першої події, `first_model_content_token` — перший непорожній вміст у NDJSON-фреймі провайдера, `first_answer_text` — передачу відповіді після перевірки схеми, цитат і політики. Адаптер `hw4-search-timing-v1` окремо вимірює `query_embedding` у Encoder.encode, `retrieval` від Qdrant через BM25 і RRF до ранжування, `rerank` у CrossEncoder з початковим завантаженням. Загальні інтервали `tool` і `search` уже включають вкладені етапи.

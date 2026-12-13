# Як вручну перевірити чергу завдань у Windows

Ви подасте два брифи, зупините API під час виконання першого й запустите його знову. Після перезапуску перше завдання має отримати `interrupted`, а друге має залишитися доступним за початковим `job_id`. Для повної перевірки відповіді моделі друге завдання має завершитися з цитатами з обох джерел.

Відкрийте **Docker Desktop**, дочекайтеся запуску рушія й відкрийте **Ollama** з меню «Пуск». Підготуйте **два вікна Windows PowerShell** під своїм звичайним обліковим записом. **A — сервер**, **B — запити**. Тримайте обидва відкритими до кінця. Для цього тесту потрібен один процес API на порті 8000. Подання брифів запускає локальну модель і використовує денну квоту ключа.

## 1. В обох вікнах — відкрийте проєкт і завантажте ключ

Скопіюйте блок спочатку в A, потім у B. Він читає ваш наявний зашифрований ключ і залишає його в пам’яті поточного вікна. Вводити чи копіювати сам ключ не потрібно.

```powershell
$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath 'C:\PROJECTS\r_d_course_DM_assistant\.worktrees\hw4-production-api'

$encrypted = (Get-Content -LiteralPath '.\hw4\runtime\local-api-key.dpapi' -Raw -Encoding UTF8).Trim()
$secureKey = ConvertTo-SecureString -String $encrypted
try {
    $env:HW4_LOCAL_API_KEY = [System.Net.NetworkCredential]::new('', $secureKey).Password
} finally {
    $secureKey.Dispose()
}
if ([string]::IsNullOrWhiteSpace($env:HW4_LOCAL_API_KEY)) { throw 'Local key is empty' }
'Key loaded'
```

**Очікуйте** `Key loaded` в обох вікнах. Якщо Windows повідомить про помилку розшифрування, відкрийте PowerShell під тим обліковим записом Windows, у якому збережено ключ.

## 2. Вікно A — перевірте модель і запустіть Redis

```powershell
$env:HW4_OLLAMA_BASE_URL = 'http://127.0.0.1:11434'
$env:HW4_OLLAMA_MODEL = 'qwen3-hw4-instruct:4b'
$env:HW4_OLLAMA_CONTEXT = '4096'
$tags = Invoke-RestMethod -UseBasicParsing -Uri "$env:HW4_OLLAMA_BASE_URL/api/tags" -TimeoutSec 10
if ($env:HW4_OLLAMA_MODEL -notin $tags.models.name) { throw 'Local model tag is missing' }
"Model ready: $env:HW4_OLLAMA_MODEL"

docker compose -f .\hw4\compose.redis.yml up -d --wait redis
if ($LASTEXITCODE -ne 0) { throw 'Redis startup failed' }
$binding = docker compose -f .\hw4\compose.redis.yml port redis 6379
if ($LASTEXITCODE -ne 0 -or $binding -notmatch '^127\.0\.0\.1:\d+$') { throw 'Redis port unavailable' }
$env:HW4_REDIS_URL = "redis://$binding/0"
docker compose -f .\hw4\compose.redis.yml exec -T redis redis-cli ping
```

**Очікуйте** `Model ready: qwen3-hw4-instruct:4b` та `PONG`. Якщо Ollama не відповідає, запустіть його з меню «Пуск» і повторіть блок. Якщо отримали саме `Local model tag is missing`, відновіть локальний тег командами нижче у A, потім повторіть крок 2.

```powershell
ollama pull qwen3:4b-instruct-2507-q4_K_M
if ($LASTEXITCODE -ne 0) { throw 'Could not load Instruct weights' }
ollama create qwen3-hw4-instruct:4b -f .\prompts\hw4\ollama\qwen3_instruct_nothink_v1.Modelfile
```

## 3. Вікно A — запустіть API

Блок налаштовує публічний доступ для завантаженого ключа й використовує готове Python-середовище проєкту. Функція `Start-Hw4Api` залишиться в цьому вікні для перезапуску.

```powershell
$grants = @{}
$grants[$env:HW4_LOCAL_API_KEY] = @{ principal = 'public-demo'; campaigns = @(); can_confirm = $false }
$env:HW4_API_KEYS_JSON = ConvertTo-Json -InputObject $grants -Depth 4 -Compress

function Start-Hw4Api {
    & .\hw4\.venv\Scripts\python.exe -m uvicorn hw4.api:create_app --factory --workers 1 --no-access-log --host 127.0.0.1 --port 8000
}
Start-Hw4Api
```

**Очікуйте** `Application startup complete` та `Uvicorn running on http://127.0.0.1:8000`. Вікно A залишиться зайнятим сервером. Перейдіть у **B**. Якщо порт 8000 уже зайнятий попереднім запуском вашого API, зупиніть той запуск через `Ctrl+C` у його вікні й повторіть `Start-Hw4Api` у A.

## 4. Вікно B — підготуйте запити

```powershell
$api = 'http://127.0.0.1:8000'
$headers = @{ 'X-API-Key' = $env:HW4_LOCAL_API_KEY }
$documents = @('dm_redwater_nell_vey', 'dm_witchlight_borrowed_echo_booth')
$body = @{ brief = @{ source_ids = $documents } } | ConvertTo-Json -Depth 4 -Compress

function Submit-Brief {
    $reply = Invoke-WebRequest -UseBasicParsing -Method Post -Uri "$api/jobs" -Headers $headers -ContentType 'application/json; charset=utf-8' -Body $body
    if ($reply.StatusCode -ne 202) { throw "Unexpected HTTP status: $($reply.StatusCode)" }
    $ticket = $reply.Content | ConvertFrom-Json
    Write-Host "HTTP 202  $($ticket.status_url)"
    return $ticket
}
function Get-BriefStatus($ticket) {
    Invoke-RestMethod -UseBasicParsing -Uri ($api + $ticket.status_url) -Headers $headers
}
(Invoke-RestMethod -UseBasicParsing -Uri "$api/healthz").status
```

**Очікуйте** `ok`. Цей блок лише готує команди й перевіряє доступність API. Завдання створюються у наступному кроці.

## 5. Вікно B — подайте обидва брифи й одразу зупиніть API у вікні A

Запустіть блок **один раз**. Він подасть два завдання, збереже їхні квитанції у `$first` і `$second` та покаже їхній стан. Кожен повтор блоку створює ще два завдання. Якщо з’єднання обірвалося під час POST, Redis уже міг прийняти завдання, і повторне подання може знову витратити токени.

```powershell
$first = Submit-Brief
$second = Submit-Brief
$until = (Get-Date).AddSeconds(30)
do {
    $one = Get-BriefStatus $first
    $two = Get-BriefStatus $second
    if ($one.status -ne 'queued') { break }
    Start-Sleep -Seconds 2
} while ((Get-Date) -lt $until)
$one, $two | Format-Table job_id, status, reason
```

**Очікуйте** два рядки `HTTP 202` з різними ID. У таблиці перший рядок має бути **`running`**, другий — **`queued`**. Щойно побачите таку пару, **перейдіть у A й натисніть Ctrl+C один раз**. Дочекайтеся `Application shutdown complete` і повернення запрошення PowerShell. Вікно B та Docker Desktop залиште відкритими.

Якщо перше завдання вже `succeeded` або `failed`, момент переривання минув. У полі `reason` видно причину помилки. Для нової спроби дочекайтеся завершення другого завдання й повторіть крок 5. Якщо обидва ще `queued`, перегляньте їх знову командами `Get-BriefStatus $first` і `Get-BriefStatus $second`.

## 6. Вікно A — запустіть лише API знову

У тому самому вікні A виконайте блок. Перша команда перевіряє, що Redis досі працює, а функція запускає сервер із попереднім ключем і налаштуваннями.

```powershell
$pong = docker compose -f .\hw4\compose.redis.yml exec -T redis redis-cli ping
if ($LASTEXITCODE -ne 0 -or $pong -ne 'PONG') { throw 'Redis is unavailable' }
$pong
Start-Hw4Api
```

**Очікуйте** `PONG`, а потім знову `Uvicorn running on http://127.0.0.1:8000`. Поверніться у B.

## 7. Вікно B — прочитайте обидва початкові завдання

```powershell
$one = Get-BriefStatus $first
$one | Format-List job_id, status, reason

$until = (Get-Date).AddMinutes(5)
do {
    $two = Get-BriefStatus $second
    Write-Host "Second job: $($two.job_id)  $($two.status)"
    if ($two.status -notin @('queued', 'running')) { break }
    Start-Sleep -Seconds 5
} while ((Get-Date) -lt $until)

if ($two.status -eq 'succeeded') {
    $two.result.answer
    $two.result.sources | Format-Table document_id, version, pages, section, anchor
    $returnedIds = @($two.result.sources.document_id | Sort-Object -Unique)
    [pscustomobject]@{
        JobIdMatches   = ($two.job_id -eq $second.job_id)
        TraceMatches   = ($two.result.trace_id -eq $second.trace_id)
        SourcesMatch   = (($returnedIds -join ',') -eq (($documents | Sort-Object) -join ','))
    } | Format-List
} else {
    $two | Format-List job_id, status, reason, expires_at
}
```

| Що побачите | Як прочитати результат |
|---|---|
| Перше завдання має `interrupted` і `worker_interrupted` | API зафіксував переривання. Для нової спроби потрібне нове подання, оскільки попередній виклик міг уже витратити токени. |
| Друге має `succeeded`, видно текст брифу, усі три перевірки дорівнюють `True` | Черга пережила перезапуск. Відповідь належить початковому завданню й містить цитати з обох вибраних документів. |
| Друге з початковим ID має `failed` | Завдання збереглося. Для `insufficient_evidence` бракує підтверджень з обох джерел. `daily_token_limit` означає вичерпання квоти ключа, яка оновлюється о 00:00 UTC. |
| Через п’ять хвилин друге ще `queued` або `running` | Повторіть лише крок 7. Опитування зчитує наявне завдання. |
| Перше вже має `succeeded` або `failed` після перезапуску | Воно встигло завершитися до зупинки процесу. Щоб перевірити саме переривання, повторіть кроки 5–7 з новою парою. |

Якщо запит повернув `401`, повторіть крок 1 у B та заново виконайте крок 4, який формує заголовок із ключем. Для `404` перевірте, що зберегли початкові квитанції, ключ та ім’я `public-demo`. За замовчуванням запис доступний годину від подання. При HTTP `429` зачекайте кількість секунд із заголовка `Retry-After` й повторіть читання статусу.

**Завершення.** У вікні A натисніть `Ctrl+C`, щоб зупинити тестовий API. Redis можна залишити запущеним. Видалення його тому видаляє і збережені завдання.

### Автоматична перевірка за бажанням

Щоб окремо повторити сценарій перезапуску на справжньому Compose Redis із керованою моделлю, виконайте цю команду з кореня worktree.

```powershell
.\hw4\.venv\Scripts\python.exe -m hw4.job_redis_smoke --http-restart
```

Для офлайн-перевірки маршрутів є команда `.\hw4\.venv\Scripts\python.exe -m unittest hw4.tests.test_jobs_api -v`. Атомарність і строк дії записів на справжньому Redis перевіряє `.\hw4\.venv\Scripts\python.exe -m hw4.job_redis_smoke`.

10 грудня 2026 року сценарій перезапуску пройшов з двома життєвими циклами FastAPI та нульовою кількістю викликів Ollama. Того дня також пройшли 87 офлайн-тестів і перевірка атомарності черги. [Журнал перезапуску](../evals/hw4/evidence/20261210T143657777517Z_jobs-final-redis-http/console.log) · [Офлайн-тести](../evals/hw4/evidence/20261210T143635742306Z_jobs-final/console.log) · [Перевірка Redis](../evals/hw4/evidence/20261210T143153013505Z_jobs-compose-real/console.log).

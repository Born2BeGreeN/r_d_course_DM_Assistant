# Три хвилини з Adventure Assistant

**Перед показом.** [Підготуйте й запустіть стек](../README.md#запуск-hw4-у-docker). Коли обидва контейнери стануть `healthy`, відкрийте [стіл Майстра](http://127.0.0.1:8000/ui/) на порту `HW4_PORT` (типово 8000). [Знайдіть обидва ключі за правами](../README.md#перший-вхід-і-нотатка) поза трансляцією. Увійдіть ключем кампанії, залиште «Приватний чат» і «Кампанія A». Під час показу UI діліться лише вікном браузера. Ключ підтвердження вводьте в масковане поле без демонстрації редактора чи історії буфера обміну.

**Запасний приклад.** До репетиції вручну створіть і підтвердьте нотатку «Демо · Переправа» з текстом «Нелл веде облік на західній пристані. dm_redwater_nell_vey#meeting-nell». Відкрийте її зі списку в другій вкладці з тим самим доступом. Це синтетичний приклад для показу без моделі. Якщо стек недоступний, окремо позначте [знімок перегляду](../docs/hw4/note-preview.png) і [відкритий запис](../docs/hw4/desk.png) як попередню офлайн-перевірку. Для другої половини виступу заздалегідь [підготуйте термінал](#підготовка-термінала).

### 0:00–1:30 · Від запитання до нотатки

| Час | Дія та репліка |
|---|---|
| 0:00–0:12 | Надішліть `In the adventure sources, where does Nell work?` «Готую сцену біля переправи. Мені потрібні місце зустрічі з Нелл і джерело». |
| 0:12–0:35 | Покажіть етап і час очікування. «Відповідь з’явиться після перевірки». Розгорніть «Деталі», покажіть ID запиту, документ і якір. Звірте з [Meeting Nell at the west landing](../data/hw2/html/redwater-nell-vey.html#meeting-nell). Це окремий авторський HTML-матеріал. |
| 0:35–0:50 | Якщо джерело збігається, натисніть «До чернетки», введіть назву «Нелл на західній пристані». «Скопіював текст разом із джерелом. Можу його змінити». |
| 0:50–1:15 | «Зберегти» → окремий ключ людини → «Переглянути запит». «Зараз є лише пропозиція». Звірте кампанію, назву, точний текст та час дії. Лише за збігу натисніть «Підтвердити». |
| 1:15–1:30 | Дочекайтеся відкриття запису. «До списку» → «Новий чат» → виберіть цей запис за назвою та коротким кодом. «Чат порожній, а нотатка з джерелом залишилася в кампанії». |

**Якщо до 0:35 відповіді немає, отримали відмову або джерело не збігається**, назвіть фактичний результат. Перейдіть у підготовлену вкладку. «Цю демонстраційну нотатку я зберіг заздалегідь». Звірте якір, натисніть «Створити копію», змініть назву й продовжуйте з «Зберегти». Якщо запис не підтверджено, покажіть стан операції й не оголошуйте успіх. Після показу від’єднайтеся в обох вкладках.

### 1:30–2:15 · Контрольований збій і локальний inbox

Перемкніть показ на підготовлене вікно термінала з очищеним екраном. Скажіть «Для цього епізоду запускаю окремий тестовий процес». Команда викликає ті самі FastAPI-обробники, підключає тестовий транспорт провайдера і тимчасовий inbox. Запущений Compose продовжує обслуговувати звичайні запити.

```powershell
.\hw4\.venv\Scripts\python.exe -m evals.hw4.operations_probe --demo
```

Покажіть перший рядок: для 5xx шлюз повернув JSON **503** і `Retry-After: 5`. При таймауті після SSE-заголовків клієнт отримав HTTP 200 і одну кінцеву подію `error`. Це реалізована деградація. Шлюз закінчив запит без згенерованої відповіді й повторного білінгу. Після третьої помилки за 60 с тест прочитав `firing` із файлу чергового. Після успішного контрольного запиту та переведення тестового годинника з’явився `recovered`. Дія чергового — перевірити готовність Ollama й навантаження воркера та черги. Зовнішні повідомлення не надсилались. [Прочитані рядки inbox та відповідь клієнту](../evals/hw4/submission/fault_recording.json)

Ін'єкція існує лише в локальному тесті. Поле `fault` у звичайному JSON дає 422. Заголовок `X-Demo-Fault` не впливає на генерацію. Виробничий API не має маршруту, який вмикає штучний збій. [Тест межі](tests/test_operations_api.py)

### 2:15–3:00 · Метрики та рішення за критеріями

```powershell
$m = Invoke-RestMethod "$api/metrics" -Headers @{ 'X-API-Key' = $env:HW4_OPERATOR_API_KEY }
$m.latency.first_answer_text.stream
$m.saturation | Select-Object model_attempts_active,queue_depth,queue_limit
```

Ці числа стосуються діючого Compose. Для контрольованого збою показуйте рядки тестового inbox із попереднього кроку.

| Що показати ментору | Що сказати |
|---|---|
| 60 теплих спроб на плече | «Ціль була −30% середньої затримки. OFF 56,993 с, ON 59,649 с. Стало повільніше на 4,66%, помилок було 2 та 8. Перемикач вимкнено». |
| Поведінкові перевірки за початковими правилами | «HW2 в обох прогонах виконав 20/20, обидва FAIL. У HW3 обидва повтори дали 9/29 OFF та 10/29 ON за v1 і reviewed v2. Агрегованого порога HW3 немає. Несанкціонованих записів — 0. Приймання оптимізації BLOCKED». |

[Звіт із повними знаменниками й поіменними невдачами](../REPORT.md) · [Критерії та перевірки](../evals/hw4/SUBMISSION_CHECKLIST.md)

### Підготовка термінала

Поза трансляцією виконайте `uv sync --project hw4 --locked --python 3.12` для локальної симуляції, потім виконайте блок нижче у другому вікні PowerShell з кореня репозиторію. Він прогріває локальну Ollama, готує операторський доступ до метрик та змінні для додаткової перевірки API. [Перевірка Ollama](DEPLOYMENT.md)

```powershell
$api = 'http://127.0.0.1:8000'  # Підставте HW4_PORT, якщо ви його змінили.
$ollama = 'http://127.0.0.1:11434'  # Адреса для оболонки хоста.
$warmup = @{ model = 'qwen3-hw4-instruct:4b'; prompt = ''; stream = $false; keep_alive = '10m' } | ConvertTo-Json
$ready = Invoke-RestMethod "$ollama/api/generate" -Method Post -ContentType 'application/json' -Body $warmup
if (-not $ready.done) { throw 'Local model is not ready' }
ollama ps
$OutputEncoding = [Console]::OutputEncoding = [Text.UTF8Encoding]::new($false)
$line = Get-Content .env -Encoding UTF8 | Where-Object { $_ -match '^HW4_API_KEYS_JSON=' } | Select-Object -Last 1
$grants = $line.Substring($line.IndexOf('=') + 1).Trim().Trim("'") | ConvertFrom-Json
$env:HW4_PUBLIC_API_KEY = ($grants.PSObject.Properties | Where-Object { $_.Value.campaigns.Count -eq 0 -and -not $_.Value.can_observe } | Select-Object -First 1).Name
$env:HW4_OPERATOR_API_KEY = ($grants.PSObject.Properties | Where-Object { $_.Value.can_observe -eq $true } | Select-Object -First 1).Name
Remove-Variable line,grants
if (-not $env:HW4_PUBLIC_API_KEY -or -not $env:HW4_OPERATOR_API_KEY) { throw 'Missing demo role' }
$body = @{ mode = 'public_lookup'; question = 'In the adventure sources, where does Nell work?' } | ConvertTo-Json -Compress
$recording = Get-Content evals/hw4/submission/live_stream.json -Raw -Encoding UTF8 | ConvertFrom-Json
```

### Окрема перевірка потоку для розробників

За потреби після виступу повторіть публічний запит у тому самому вікні через curl 8.3+. Архівний запис нижче фіксує попередній прогін API до появи вебінтерфейсу.

```powershell
Invoke-RestMethod "$api/healthz"
```

```powershell
$body | curl.exe -sS -N --max-time 60 --variable '%HW4_PUBLIC_API_KEY' --expand-header 'X-API-Key: {{HW4_PUBLIC_API_KEY}}' -H 'Content-Type: application/json' --data-binary '@-' "$api/v1/ask/stream"
```

Вкажіть на перший `progress`, на `first_model_content_token`, потім на `result.answer`, `sources` і спільний `trace_id`. Текст публікується одним блоком після перевірки. В записаному прогоні Нелл працювала обліковицею переправи на західній пристані. Якір джерела — `dm_redwater_nell_vey#meeting-nell`. Поточний прогін отримає власний ідентифікатор.

**Якщо модель не вкладається в хвилину або відповідає інакше.** Назвіть результат живого прогону. Скажіть «Зараз показую запис попереднього реального запиту» і виведіть його. У цьому записі перша подія була через 24 мс, вміст моделі gateway побачив через 19,233 с, перевірений текст дійшов до клієнта через 21,294 с. Повна відповідь надійшла за 21,301 с. Запис містить таймінги пошуку, викликів моделі та перевірок з тієї самої траси. [Очищений запис](../evals/hw4/submission/live_stream.json)

```powershell
$recording | Select-Object kind,model,trace_id,client_first_visible_answer_ms,client_e2e_ms
$recording.public_result.answer
$recording.public_result.sources | Format-Table document_id,anchor
$recording.server_spans | Where-Object { $_.stage -in 'model','query_embedding','retrieval','rerank','output_guardrail' } | Format-Table stage,outcome,duration_ms
```

Для власного нового запису використайте той самий публічний ключ і команду нижче. Файл створюється лише за новим шляхом. За нестандартного порту додайте `--port <порт>`. [Код запису та перевірки трас](../evals/hw4/record_stream.py)

```powershell
$dest = Join-Path $env:TEMP ("hw4-stream-" + [guid]::NewGuid().ToString('N') + ".json")
.\hw4\.venv\Scripts\python.exe -m evals.hw4.record_stream --output $dest
```

Після показу та запису очистіть ключі з поточного вікна командою `Remove-Item Env:HW4_PUBLIC_API_KEY,Env:HW4_OPERATOR_API_KEY`.

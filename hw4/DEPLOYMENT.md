# Локальний HW4 API через Docker Compose

Працюйте з кореня репозиторію, де лежить `compose.yaml`. Потрібні Docker з Linux-контейнерами, BuildKit та Compose v2.17+ із підтримкою `additional_contexts`, локальний Ollama і Python 3.11+ на хості для підготовки. У Linux можна замінити `python` на `python3`. Публічний API буде за адресою `http://127.0.0.1:8000`. Команди Docker виконує власник локального Docker Engine.

Результати запуску з чистого checkout містять версії середовищ, перевірку справжнього Redis, підтверджений виклик Ollama та команди повторення. [Звіт про перевірку пакета](../evals/hw4/DEPLOYMENT_VERIFICATION.md)

## 1. Підготуйте модель на хості

Запустіть Ollama. Один раз отримайте ваги й створіть локальний профіль Instruct-2507 з файлу репозиторію. Ці команди однакові для PowerShell та Linux.

```console
ollama pull qwen3:4b-instruct-2507-q4_K_M
ollama create qwen3-hw4-instruct:4b -f prompts/hw4/ollama/qwen3_instruct_nothink_v1.Modelfile
ollama list
```

**Перевірка готовності на хості.** Для Ollama, що слухає loopback, виконайте наведену команду. Вона має завершитися кодом 0. Якщо Ollama слухає іншу приватну адресу, підставте її у URL.

```console
python -c "import json,urllib.request; tags=json.load(urllib.request.urlopen('http://127.0.0.1:11434/api/tags',timeout=5)); assert any(m['name']=='qwen3-hw4-instruct:4b' and m.get('size',0)>1000000 and not m.get('remote_host') for m in tags['models']); print('Local model ready')"
```

## 2. Перевірте маршрут із Docker до хоста

**Windows або macOS із Docker Desktop.** Спочатку залиште Ollama на loopback. Compose звертається до `host.docker.internal:11434`. Перевірте цей маршрут з тимчасового контейнера наведеною нижче командою. Якщо Desktop не пересилає з’єднання на loopback, оберіть приватну адресу віртуального інтерфейсу, доступну з Docker. У Windows адреси видно через `Get-NetIPAddress -AddressFamily IPv4`. Для вибраної адреси задайте `OLLAMA_HOST=<адреса>:11434` для процесу Ollama, перезапустіть його та встановіть `HW4_OLLAMA_BASE_URL=http://<адреса>:11434` у кореневому `.env`. Дозвіл у локальному firewall обмежте TCP 11434 на цій адресі та джерельною підмережею Docker. Не відкривайте порт на публічному або Wi-Fi інтерфейсі.

**Нативний Linux із Docker Engine, який підтримує `host-gateway`.** Compose додає `host.docker.internal:host-gateway`. Типову приватну адресу хоста показує перша команда. Для окремого процесу Ollama можна запустити сервер на цій адресі з другого рядка. Якщо Ollama вже працює як systemd-сервіс, передайте йому ті самі `OLLAMA_HOST` та `OLLAMA_NO_CLOUD` через його environment і перезапустіть саме цей сервіс. Для `ollama pull/list/create` у клієнтській оболонці встановіть `export OLLAMA_HOST="http://${bridge_ip}:11434"`. Обмежте вхідні з'єднання firewall підмережею локального Compose на приватну адресу bridge, включно з правилом заборони для зовнішніх інтерфейсів. Для rootless/нестандартної мережі перевірте фактичну приватну адресу та вкажіть її у `HW4_OLLAMA_BASE_URL`.

```sh
bridge_ip=$(docker network inspect bridge --format '{{(index .IPAM.Config 0).Gateway}}')
OLLAMA_HOST="${bridge_ip}:11434" OLLAMA_NO_CLOUD=1 ollama serve
```

**Перевірка з контейнера.** Команда тільки читає список локальних моделей. Для явно вказаної приватної адреси замініть `host.docker.internal` у URL на цю адресу. Подальшу генерацію через сам API перевіряє крок 5.

```console
docker run --rm --add-host=host.docker.internal:host-gateway python:3.12.12-slim@sha256:f3fa41d74a768c2fce8016b98c191ae8c1bacd8f1152870a3f9f87d350920b7c python -c "import json,urllib.request; tags=json.load(urllib.request.urlopen('http://host.docker.internal:11434/api/tags',timeout=8)); assert any(m['name']=='qwen3-hw4-instruct:4b' for m in tags['models']); print('Container sees local model')"
```

## 3. Створіть ключі та підготуйте публічні файли

Виконайте на хості з кореня репозиторію:

```console
python -m hw4.deployment.demo_env
python -m hw4.deployment.assets prepare
docker compose config --quiet
```

Перша команда створює в ігнорованому Git файлі `.env` чотири випадкові секрети у `HW4_API_KEYS_JSON`. Публічний ключ має порожній список кампаній. Окремі ключі належать агенту кампанії A, людині для підтвердження у тій самій кампанії та оператору для `/metrics`. Якщо в `.env` уже є цей запис, команда зберігає його. `.env.example` містить зразок формату. Надавайте доступ до `.env` лише локальному власнику. Для перевірки конфігурації завжди використовуйте `--quiet`, оскільки звичайний `docker compose config` розгортає значення секретів. Compose передає API лише перелічені в `compose.yaml` змінні.

Друга команда завантажує закріплені версії п’яти публічних файлів для query encoder, reranker і токенізаторів та перевіряє кожен SHA-256. Якщо вони вже є в локальному HW2, замість завантаження виконайте `python -m hw4.deployment.assets prepare --source data/hw2`. В обох випадках вихід — `.hw4-public-assets` поза контекстом збірки. Для окремого диска чи чистого checkout вкажіть `--output <каталог>` і задайте у `.env` `HW4_PUBLIC_ASSET_DIR=<абсолютний каталог>` (у Windows зручно `C:/...`). Для повторної перевірки є `python -m hw4.deployment.assets verify --output <каталог>`. Індекс з checkout не потрібен. [Точні URL, ревізії та SHA-256](deployment/assets.py)

## 4. Запустіть API та Redis

За замовчуванням Docker отримує Python-пакети під час збірки. Якщо завантаження з Docker переривається, для Linux x86_64 можна заздалегідь підготувати окремий каталог публічних wheels на хості:

```console
python -m hw4.deployment.wheels prepare
```

Команда готує wheels для трьох locked-середовищ і перевіряє їхні SHA-256. Запишіть у кореневий `.env` рядок `HW4_PUBLIC_WHEEL_DIR=./.hw4-public-wheels`. Для наявної колекції публічних wheels можна вказати `--source <каталог>`; для окремого диска — `--output <каталог>` і цю саму абсолютну адресу у `HW4_PUBLIC_WHEEL_DIR`. BuildKit отримує каталог як контекст `public_wheels`. Вибирайте тільки підготовлений каталог wheels — цей контекст читає збирач образу. Ваги пошукових моделей лишаються в окремому read-only монтуванні `HW4_PUBLIC_ASSET_DIR`. У Linux UID 10001 має мати права читання й проходу до каталогів у ньому. [Файли та контрольні суми wheels](deployment/wheels.py)

Для звичайної збірки та для збірки з підготовленими wheels використовуйте одну команду.

```console
docker compose up --build
```

На першому запуску образ встановлює три окремі locked-середовища на Python 3.12.12. Compose чекає успішного Redis PING. Від імені UID 10001 застосунок перевіряє публічний корпус і ваги, готує в окремому томі локальний індекс і перевіряє пошук HW2 та виклик MCP HW3. Для наступних запусків використовуйте ту саму команду. У другому терміналі перевірте стан:

```console
docker compose ps
docker compose exec -T redis redis-cli ping
python -c "import json,urllib.request; print(json.load(urllib.request.urlopen('http://127.0.0.1:8000/healthz',timeout=5)))"
```

Очікувані результати — `healthy`, `PONG`, потім `{'status': 'ok'}`. У журналі сервісу `public_index` повідомляє `built` або `verified` та кількість публічних фрагментів. `subprocess_readiness` підтверджує реальні результати пошуку й читання синтетичної відсутньої нотатки через MCP. Якщо порт зайнято, внесіть `HW4_PORT=18000` у `.env`, повторіть запуск і підставте 18000 у хостову адресу. Внутрішній порт API — 8000. Redis працює в окремій внутрішній мережі без опублікованого порту.

## 5. Перевірте справжній запит до локальної моделі

З другого термінала, з тим самим Compose-проєктом і кореневою `.env`, виконайте:

```console
python -m hw4.deployment.live_smoke
```

Команда викликає `POST /v1/ask` у режимі `public_lookup` із синтетичним публічним запитанням про Нелл, бере публічний ключ із конфігурації всередині контейнера й знаходить відповідні серверні записи за `trace_id`. У результаті є статус API, налаштований URL і тег, кількість джерел та отриманий від Ollama HTTP 200 для модельних викликів саме цього запиту. Результат `abstain` можливий навіть за справного транспорту. Код 1 означає, що перевірка не підтвердила модельний виклик. У HW4 HTTP-клієнт створює FastAPI lifespan із серверного `HW4_OLLAMA_BASE_URL`. Нативний CLI HW3 використовує окремий subprocess і фіксований localhost. У збірці HW4 працює локальний асинхронний Ollama-провайдер без платного failover. [HTTP-шлях HW4](api.py) · [CLI-транспорт HW3](../hw3/ollama_transport.py)

**Окрема інтеграційна перевірка справжнього Redis** запускається з хоста командою `python -m evals.hw4.ci_redis`. Вона створює власний тимчасовий Compose-проєкт і том, перевіряє атомарні ліміти, закінчення вікна й стан завдань після відновлення з'єднання, потім прибирає власні ресурси. Для цієї команди модель і демо-ключі не потрібні.

## Дані під час перезапуску

| Монтування | Хто пише | Що відбувається після перезапуску |
|---|---|---|
| `/opt/hw4-public-assets` | Хост на етапі підготовки. API читає файли | На старті хеші перевіряються знову |
| `indexes:/app/data/hw2/indexes` | Власник пошуку HW2 | Зберігається відтворюваний індекс. Один процес API обслуговує один embedded Qdrant |
| `app-state:/app/hw4/runtime` | API UID 10001 | Зберігаються локальний inbox оператора та, за типового для Compose `HW4_PERSIST_NOTES=1`, підтверджені нотатки й квитанції v1 у приватному каталозі `notebooks/`. Історія, ключі підпису й непідтверджені пропозиції завершуються разом із сесією. Старі тимчасові бази не мігрують автоматично |
| `redis-data:/data` | Redis з AOF | Квоти, черга та результати живуть до своїх строків. Після рестарту API queued-завдання доступні, покинуте running-завдання позначається interrupted. Кеш відповіді також прив’язаний до підпису поточного процесу |

`docker compose restart api` перезапускає лише застосунок. `docker compose down` зберігає томи цього Compose-проєкту. Після видалення томів завдання, бюджети і локальні операційні дані в цих томах втрачаються. Для нової демонстрації з чистим станом оберіть інше ім’я Compose-проєкту та вільний loopback-порт. Кілька реплік API не підтримуються.

Якщо старт відхиляє пошкоджений похідний індекс, зупиніть стек командою `docker compose down`, звірте ім’я тому `<назва_проєкту>_indexes` і видаліть **лише цей том**. Наступний `docker compose up --build` збудує його з перевірених публічних файлів. Томи Redis та стану API для цієї дії не потрібні.

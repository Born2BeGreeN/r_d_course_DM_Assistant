# Локальна перевірка пакета HW4

Перевірено гілку `hw4-production-api` на Docker Desktop для Windows з Linux-контейнерами amd64. Ревізія застосунку й тестів — `ede582f5a1764bc227e3dafbd92ce9d07db7c91e`, база HW3 — `3a7424d5fcd8728ba5a86b401eaaf4e77ee60168`. Перевірки виконувалися на локальному Docker Engine 29.10.1 з Compose 5.8.1. [Інструкція від підготовки до першого запиту](../../hw4/DEPLOYMENT.md)

| Перевірка | Результат | Що саме виміряно |
|---|---|---|
| Офлайн, Linux | PASS | 159 із 159 тестів, 0 пропусків, 76,895 с. Python і системний аудит дочірніх процесів зафіксували 0 спроб IP-з'єднань. Контрольна спроба у дочірньому процесі дала очікуваний код 1 |
| Справжній Compose Redis 7.4.12 | PASS | 32 одночасні резервування, 10 прийнято, 22 відхилено. Перевірено незалежний другий ключ, повторне врегулювання, строк вікна, Retry-After і спливання кешу |
| Завдання у справжньому Redis | PASS | 4 із 12 записів прийнято, 1 із 12 одночасних claim успішний. Після відкриття нового клієнта 3 queued збереглися, 1 running отримав interrupted. Перевірено іншого власника й фактичне спливання TTL |
| Образ з чистого checkout | PASS | Збірка з `--no-cache` завершилася з кодом 0. Під UID 10001 усі три інтерпретатори мають версію 3.12.12. У зібраному образі каталоги індексу і стану порожні |
| Перший старт із порожнім томом | PASS | Завантажено 5 публічних файлів, 271 132 288 байтів. На старті перевірено хеші всіх п'яти, збудовано індекс 949 фрагментів. Окремий процес пошуку HW2 повернув 5 фрагментів. Сервер MCP HW3 оголосив 2 інструменти і відповів `NOT_FOUND` на читання із порожньої синтетичної бази |
| GitHub-hosted Actions | Не запускали | Workflow налаштовано на кожен push і pull request. Результати вище отримано локально |

### Як повторити перевірку

Нижче команди PowerShell. Виконайте перші три рядки в окремому каталозі репозиторію. У тесті каталог призначення був новим detached worktree. Команда `git status` не вивела жодного шляху. До підготовки в ньому не було `.env`, жодного з трьох `.venv`, ваг, томів, індексу або робочого стану HW4.

```powershell
$rev = 'ede582f5a1764bc227e3dafbd92ce9d07db7c91e'
git worktree add --detach ../hw4-package-verify $rev
Set-Location ../hw4-package-verify
git rev-parse HEAD
git status --porcelain=v1 --untracked-files=all
python -B -m hw4.deployment.demo_env
```

Під час вимірювання підготовлені каталоги були поза чистим checkout. Створіть їх у виділеній для перевірки директорії й додайте лише наведені несекретні налаштування до щойно згенерованого `.env`. За потреби виберіть вільний порт і унікальну назву проєкту.

```powershell
$bundles = Join-Path (Split-Path $PWD.Path) 'hw4-verification-inputs'
$assets = Join-Path $bundles 'public-assets'
$wheels = Join-Path $bundles 'public-wheels'
python -B -m hw4.deployment.assets prepare --output $assets
python -B -m hw4.deployment.assets verify --output $assets
python -B -m hw4.deployment.wheels prepare --output $wheels
Add-Content .env ('HW4_PUBLIC_ASSET_DIR=' + $assets.Replace('\','/'))
Add-Content .env ('HW4_PUBLIC_WHEEL_DIR=' + $wheels.Replace('\','/'))
Add-Content .env 'COMPOSE_PROJECT_NAME=hw4-package-verify-ede582f'
Add-Content .env 'HW4_PORT=18796'
docker compose config --quiet
docker compose --progress plain build --no-cache api
python -B -m evals.hw4.ci_redis --image hw4-package-verify-ede582f-api:latest
docker compose up --build
```

Для фактичного прогону ваги отримано з нуля командою `python -m hw4.deployment.assets prepare --output hw4/runtime/package-test/public-assets` в основному робочому дереві. Перша спроба мережевої збірки Python-залежностей зупинилася на завантаженні wheel. Для успішної збірки виконано `python -m hw4.deployment.wheels prepare --source hw4/runtime/hw2-step9-local20261213/repo/.wheelhouse`. За збігом SHA-256 використано 44 публічні wheels, ще 26 завантажено, разом 119 908 308 байтів. Запуск без `--source` готує той самий набір. Хостові середовища Python та готові індекси у збірці не використовувалися. Окрема перевірка Redis створила й прибрала власний Compose-проєкт `hw4-ci-redis-e32257800281`.

### Офлайн-тести й контроль складу образу

У Linux-фазі тестів запущено `bash scripts/hw4-ci-offline.sh --isolated` у контейнері з `--network none`. Тестовий клієнт використовує ASGI, контрольовану модель через FastAPI dependency override, пам'яттєве сховище та три короткі синтетичні уривки. Перевірені JSON, SSE, постановка й читання завдань, healthz, метрики, права доступу, помилки провайдера й лімітів. Архів ревізії мав SHA-256 `1b55d3d0d96cee01a98c73cc22c0881635c1c55c4f4c963572c986513f2da94e`. [Точні команди Linux, stdout і негативний контроль](evidence/20261213T213614Z_package-linux-offline/result.json)

Контрольні суми lock-файлів усередині образу й на хості збіглися.

| Шлях у контейнері | SHA-256 |
|---|---|
| `/app/hw2/uv.lock` | `19d7daebd3420c3b84da4600e6df40b631b3f0e314a671fbfd57cb67c640bf16` |
| `/app/hw3/uv.lock` | `e95d87717b2e08ea8f4d291b7bf449884e2f204ea56c5c7e1cf22059c306ce38` |
| `/app/hw4/uv.lock` | `c6abe6d90e265a9f31c46638c87bb8d7b716e41370dc52f8bdeb71fb5200d519` |

Обидва дочірні процеси використовують власні `/app/hw2/.venv/bin/python` та `/app/hw3/.venv/bin/python`. API запущено через `/app/hw4/.venv/bin/python`. Окремо перевірено відсутність `.env`, `.git`, локальних результатів, сирих документів та хостових кешів у файловій системі образу. Публічні ваги змонтовано лише для читання.

### Справжній запит і перезапуск API

У другому терміналі з кореня того самого checkout виконано наступні команди. Усі перевірки завершились із кодом 0.

```powershell
docker compose ps
docker compose exec -T redis redis-cli ping
python -B -c "import json,urllib.request; print(json.load(urllib.request.urlopen('http://127.0.0.1:18796/healthz',timeout=5)))"
python -B -m hw4.deployment.live_smoke
docker compose restart api
docker compose up -d --wait --wait-timeout 180 --no-build
docker compose logs --no-color --no-log-prefix api | Select-String -Pattern 'public_index|subprocess_readiness'
docker compose exec -T api id -u
docker port hw4-package-verify-ede582f-redis-1
python -B -c "import json,urllib.request; print(json.load(urllib.request.urlopen('http://127.0.0.1:18796/healthz',timeout=5)))"
docker compose down
```

**API → Ollama — PASS.** Синтетичний публічний запит через справжній `POST /v1/ask` отримав HTTP 200, `status=answer`, три валідовані посилання на джерела та `trace_id=0613177e101d40289d973472cc9022db`. За цим самим ідентифікатором API зареєстрував три відповіді HTTP 200 від `qwen3-hw4-instruct:4b` через `http://host.docker.internal:11434`. Виміряні пари вхідних/вихідних токенів у порядку викликів — 2817/42, 2898/42, 3414/36. Локальний Ollama 0.40.21 уже мав цю модель. Повторне завантаження ваг самої LLM і запуск на нативному Linux-хості не перевірялися.

**Томи й мережа — PASS.** Redis відповів `PONG`, `docker port` для нього повернув порожній вивід. API був опублікований на `127.0.0.1:18796`, UID 10001. `/healthz` повернув `{"status":"ok"}` до і після перезапуску лише API. Ідентифікатор індексу в обох записах дорівнював `9bc57fcd186681ed38f61639c66d63e7a501c67451606c77860560c8ac000ff4`. Спершу отримано `built`, після перезапуску — `verified`. Обидві перевірки процесів отримали 5 результатів пошуку та 2 інструменти MCP. Перевірочний стек зупинено. Томи цієї демонстрації збережено.

Окремий локальний Git-запис `refs/notes/hw4-verification` призначений для квитанції фінального повтору після додавання цього звіту. Її можна прочитати командою `git notes --ref=hw4-verification show HEAD` у гілці подання.

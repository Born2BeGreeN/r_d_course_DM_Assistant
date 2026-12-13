# Відтворення повного HW2 gate для кроку 9

Повні прогони OFF і ON від 13.12.2026 завершилися з кодом 1. Обидва прогони перевірили 20/20 відповідей і провалили шість початкових порогів. У поданні наведені run ID, виходи, оцінки й SHA-256 первинних результатів. [Очищені оцінки, розділ native_hw2](../submission/benchmark_gates.json) · [Заморожені пороги](../../hw2/policies/thresholds_v1.json)

Заморожений answerer і judge звертаються до `localhost:11434`. Перевірка `evals.hw2.ci profile` вимагає Ollama **0.40.13** і канонічний digest `qwen2.5:3b` **357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b**. На цій станції основний Ollama має версію 0.40.21. Для HW2 Python та Ollama ділять окремий loopback у Docker, без опублікованого порту. Для обох гілок експерименту використовується той самий CPU-профіль із чотирма CPU, лімітом пам’яті сервісу 6 GiB і тією самою перевіреною версією Ollama. На цій станції обидва прогони використовують виконуваний файл із офіційного Linux CPU-релізу.

У PowerShell із кореня робочого дерева, із запущеним Docker Desktop, встановленим uv і локальною `qwen2.5:3b`, виконайте команди послідовно. Виберіть свіжий ID один раз і збережіть його для всіх команд.

```powershell
uv sync --project hw2 --locked --python 3.12.12
ollama pull qwen2.5:3b
$gate = '.\hw2\.venv\Scripts\python.exe'
$run = [DateTime]::UtcNow.ToString('yyyyMMddHHmmss')
$assets = if ($env:OLLAMA_MODELS) { $env:OLLAMA_MODELS } else { Join-Path $env:USERPROFILE '.ollama\models' }
$providerPhase = 'prepare-image'
& $gate -m evals.hw4.step9.hw2_gate stage $run --model-cache $assets
& $gate -m evals.hw4.step9.hw2_gate prepare $run
& $gate -m evals.hw4.step9.hw2_gate off $run
docker stop "hw4-step9-hw2-$run-ollama"
# Виконайте заплановану пару вимірів HW4. Потім поверніть той самий CPU-профіль.
& $gate -m evals.hw4.step9.hw2_gate $providerPhase $run
& $gate -m evals.hw4.step9.hw2_gate on $run
& $gate -m evals.hw4.step9.hw2_gate stop $run
```

Якщо Docker pip зупиниться під час завантаження, створений runner можна використати повторно. Через повільне з’єднання у виміряній конфігурації на хості перевірено 44 Linux wheel-файли за SHA-256, а потім `uv sync --locked --offline` перевірив встановлений Python 3.12.12. Швидший для цієї машини варіант постачання Ollama — офіційний Linux-реліз тієї ж версії. Остання команда отримує повний архів, перевіряє SHA-256 `c9490e0f520be21271d969e6703f012268b1d39f8b70dd58854e5bfef7a75bb6` і витягує виконуваний файл та CPU-бібліотеки. Для розпакування на хості потрібен Python 3.14+ зі стандартною підтримкою Zstandard. [Офіційний реліз із контрольними сумами](https://github.com/ollama/ollama/releases/tag/v0.40.13)

```powershell
python -m evals.hw4.step9.hw2_wheels $run
& $gate -m evals.hw4.step9.hw2_gate sync-wheelhouse $run
& $gate -m evals.hw4.step9.hw2_gate prepare-inputs $run
python -m evals.hw4.step9.hw2_release
```

Потім встановіть `$providerPhase = 'prepare-release'` та виконайте `& $gate -m evals.hw4.step9.hw2_gate $providerPhase $run`, щоб запустити цей реліз у внутрішньому loopback та перевірити незмінений `ci profile`. Продовжіть із команди `off` попереднього блоку, включно з перезапуском свого CPU-сервісу. Якщо повний OCI-образ уже є в Docker, замість завантаження архіву можна вибрати `prepare-image`. Обидві половини порівняння мають використовувати один вибраний провайдер.

На етапі `stage` утворюється ізольована копія байтів попереднього HW2, включно з reviewed gold і калібруванням. В обидва етапи вимірювання runner входить з кореня цієї копії командою `uv run --project hw2 --locked python -m evals.hw2.e2e`. Старий протокол не імпортує HW4 та не має перемикача оптимізації. Позначки off/on відносяться до порядку вимірювань. Сам вплив перемикача на шлюз перевіряється окремо через HTTP. Кожний запуск створює новий run ID та нові answer traces. Збережена копія має оригінальні відносні шляхи у `results/hw2`, а короткий розбір кожного завдання лежить у `evals/hw4/step9/hw2-<ID>/<етап>-<час>/outcomes.json`.

Вихід **0** означає проходження всіх правил. **1** означає повний прогін із порушеним порогом. **2** означає неповну оцінку. Команди off та on продовжують порівняння після червоного baseline за незмінними порогами. Значення для калібрування береться із зафіксованих 14 людських оцінок, повторно перевірених за SHA-256. У поточному протоколі це **11/14** при порозі ≥80%; навіть 20 правильних відповідей на поточний набір не змінять цей показник.

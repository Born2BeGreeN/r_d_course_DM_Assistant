# Відтворення повного HW2 gate для кроку 9

Повні прогони OFF і ON від 13.12.2026 завершилися з кодом 1. Обидва прогони перевірили 20/20 відповідей і провалили шість початкових порогів. У поданні наведені run ID, виходи, оцінки й SHA-256 первинних результатів. [Очищені оцінки, розділ native_hw2](../submission/benchmark_gates.json) · [Заморожені пороги](../../hw2/policies/thresholds_v1.json)

Історичний прогін 13.12 використовував протокол v4, Ollama 0.40.13 і `qwen2.5:3b`. Його інструкції й код доступні з окремого checkout, створеного командою `git worktree add --detach ../hw2-v4-replay 1b5a9e8337821ddad01bd4a6c422b092c886ef55`.

Для нового прогону Python та Ollama **0.40.21** ділять окремий loopback у Docker. Обидва запуски використовують актуальний протокол v5 з `qwen3-hw4-instruct:4b`, чотири CPU та 6 GiB пам’яті сервісу. Контрольні суми базової моделі й псевдоніма перевіряються перед запуском генератора й судді. [Профіль](../../hw2/ollama_profile.py) · [Пороги й прив’язка калібрування](../../hw2/policies/run_protocol_v5.json)

У PowerShell із кореня робочого дерева, із запущеними Docker Desktop та Ollama й установленим uv виконайте команди послідовно. Виберіть свіжий ID один раз і збережіть його для всіх команд.

```powershell
uv sync --project hw2 --locked --python 3.12.12
ollama pull qwen3:4b-instruct-2507-q4_K_M
ollama create qwen3-hw4-instruct:4b -f prompts/hw4/ollama/qwen3_instruct_nothink_v1.Modelfile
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

Якщо Docker pip зупиниться під час завантаження, створений runner можна використати повторно. Наведені команди перевіряють Linux wheels, готують корпус для прогону й постачають Ollama через офіційний Linux-реліз. Остання команда завантажує архів, перевіряє SHA-256 `cd138f8e33433ad7d5c227859e7dc04f6333e69fb1ad1729da5d972602064d7b` і витягує виконуваний файл та CPU-бібліотеки. Для розпакування на хості потрібен Python 3.14+ зі стандартною підтримкою Zstandard. [Офіційний реліз із контрольними сумами](https://github.com/ollama/ollama/releases/tag/v0.40.21)

```powershell
python -m evals.hw4.step9.hw2_wheels $run
& $gate -m evals.hw4.step9.hw2_gate sync-wheelhouse $run
& $gate -m evals.hw4.step9.hw2_gate prepare-inputs $run
python -m evals.hw4.step9.hw2_release
```

Потім встановіть `$providerPhase = 'prepare-release'` та виконайте `& $gate -m evals.hw4.step9.hw2_gate $providerPhase $run`, щоб запустити цей реліз у внутрішньому loopback та перевірити незмінений `ci profile`. Продовжіть із команди `off` попереднього блоку, включно з перезапуском свого CPU-сервісу. Якщо повний OCI-образ уже є в Docker, замість завантаження архіву можна вибрати `prepare-image`. Обидві половини порівняння мають використовувати один вибраний провайдер.

На етапі `stage` утворюється ізольована копія актуального HW2, включно з перевіреними людиною даними й калібруванням судді v4 для протоколу v5. Команда `uv run --project hw2 --locked python -m evals.hw2.e2e` виконується в цій копії двічі. Позначки off/on відповідають порядку вимірювань. Вплив перемикача HW4 на шлюз перевіряється окремо через HTTP. Нові результати зберігаються у `results/hw2/e2e_v5` і `evals/hw4/step9/hw2-<ID>/<етап>-<час>/outcomes.json`.

Вихід **0** означає проходження всіх правил. **1** означає повний прогін із порушеним порогом. **2** означає неповну оцінку. У протоколі v5 суддя збігся з початковими людськими оцінками у **12/14** випадках за порога ≥80%. Окремий поріг вимагає нуля помилок судді. Одна відповідь була обрізана. Історичний показник **11/14** отримано за протоколом v4. [Порівняння профілів](../../../REPORT.md#hw2-qwen3)

# HW2 CI · підготовлено до review, 30.11.2026

Workflow `.github/workflows/hw2-evals.yml` запускається на кожний push і pull_request, включно з fork PR. Repository permissions — тільки contents:read; checkout не зберігає credentials. Немає pull_request_target, paid secrets, deployment або публікації повідомлень.

## Що є quality gate

На чистому ubuntu-24.04 runner встановлюються Python 3.12.12, uv 0.13.5 та залежності з `hw2/uv.lock` через `--locked`. Root lock не змінюється. Кожний запуск:

1. Завантажує відсутні approved publisher PDFs із sources.jsonl, звіряє SHA-256 усіх approved inputs, перевіряє course gate, normalized hashes та round-trip усіх frozen chunks. HTML/Markdown з дозволом власника мають бути в checkout; відсутність не маскується шаблоном.
2. Перевіряє 20 справжніх held-out approvals, 14 calibration reviews, freeze/protocol/model/prompt/code hashes. Автоматичного reapproval/re-freeze немає. Зміна bound коду потребує явної нової версії протоколу, а не відключення перевірки в CI.
3. Завантажує E5/CrossEncoder і tokenizer за зафіксованими revisions та SHA-256, будує CPU Qdrant/BM25. Індекси й відповіді не кешуються; кешовані weights перевіряються заново.
4. Запускає CPU Ollama **0.40.13** з immutable image `ollama/ollama@sha256:b2f0122c476bc9fe7ce679d8bb4bd555351e25e2554eefb156f61cb0a89cf429`. Лише host-loopback `127.0.0.1:11434`; bind `0.0.0.0` всередині Docker потрібен для port mapping. Cloud вимкнений, GPU не передається.
5. Pull `qwen2.5:3b`; перевіряє runtime version, model digest `357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b`, manifest і всі cache blobs. Невідповідність тегу очікуваним bytes — failure, без вибору іншої моделі. Зіставляє answer/judge constants і runtime із calibration trace; перевіряє calibrated prompt/code через protocol binding.
6. Реально виконує 36 пошукових запитів: 12 reviewed development questions × dense_only/hybrid/hybrid_rerank, однакові k=5, pool=20, filters і tie rule. Перевіряє старі ручні labels проти **чинного** корпусу, не використовує старий checkpoint як результат. Для обраного hybrid_rerank вимагає macro Recall@5 ≥ 0.9 з чинного thresholds_v1.
7. Запускає **`python -m evals.hw2.e2e`**, який генерує 20 нових відповідей, пакує точні contexts, виконує deterministic scoring та справжній binary_v2/atomic_v1/faithfulness_v1 judge, застосовує незмінні thresholds_v1. Старі відповіді використовуються тільки для перевірки автентичності людської calibration, ніколи як held-out outputs. Немає pytest-only gate, mocks або cache-hit skip.

Якщо retrieval quality не досягнута, E2E все одно виконується, а спільний gate залишається nonzero. Відсутні corpus/labels/model/profile зупиняють inference видимою помилкою передумов. E2E повертає 1 за низьку якість, 2 за неповноту/помилки; CI wrapper повертає nonzero, зберігаючи дочірні коди в gate.json. Поточний відомий held-out результат **не проходить** пороги; workflow навмисно не перетворює його на green.

## Точна clean-run команда

Передумови: Linux x86_64, Docker daemon та CLI, bash/curl/GNU timeout, Python **3.12.12**, uv **0.13.5**, інтернет до PyPI, Hugging Face, trilemma.com, Docker Hub та Ollama registry. Орієнтир — 4 CPU, щонайменше 8 GiB RAM (краще більше), 15 GiB вільного диска. CPU-only hosted runner може бути повільнішим за локальну машину. Порт 11434 і container name `hw2-ollama` мають бути вільні.

Із кореня **повного опублікованого checkout**:

```bash
python3.12 -m pip install uv==0.13.5
bash scripts/hw2-ci.sh
```

Це той самий orchestration script, що в Actions. Не потрібен `.env` чи API key. Pull/download timeout обмежений; readiness — до 120 с, E2E — до 5400 с, workflow job — 120 хв. Запуск створює нові результати; не перезаписує reviewed freeze чи історичні runs.

## Артефакти й кеш

Кеш тільки weights/tokenizers/Ollama blobs, ключ включає OS/arch і hashes конфігурації моделей. Немає broad restore-keys. На кожному cache hit перевіряються hashes та виконується весь поточний retrieval/scoring.

`always()` upload зберігає `results/hw2/ci/`: driver/preparation/profile/failure logs, corpus gate, image/runtime digest, retrieval ranks/metrics, gate exit codes, Ollama logs, а також **нові** E2E reports/partial reports і exact answer traces зі збереженням шляхів. Старі результати не видаються за поточні. Якщо процес timeout/failed, partials залишаються доступними; retention — 14 днів. Cleanup/log collection не змінює failure status.

## Фактично перевірено локально

- YAML parsing: push/PR, read-only permissions, SHA-pinned actions, відсутність secrets/pull_request_target.
- `bash -n scripts/hw2-ci.sh`, Python compile, 11 E2E і 13 scorer tests — успішно.
- `python -m evals.hw2.ci prepare` та `profile` — успішно на наявному Windows checkout, існуючих bytes/weights та локальному Ollama; це **не чистий Linux runner**.
- Новий retrieval runner реально виконав 36 CPU queries. Recall@5=1.0 для всіх трьох режимів; MRR@5 dense=0.756944, hybrid=0.676389, hybrid_rerank=0.847222. Стратегію не перевибирали.
- `python -m evals.hw2.ci negative-test`: тимчасова synthetic wrong-abstention проходить справжній scorer як missing fact; за повних лічильників і поганого fact score grade дає **exit=1**, неповні metrics — **exit=2**. Дочірній процес справді завершився nonzero. Fixture видаляється з temporary directory; benchmark/thresholds не змінені.
- Офіційні GitHub release/tag SHA та Docker manifest digest перевірено через HTTPS. Docker тут не встановлено; повний container clean-run і GitHub Actions **не запускалися**. Remote status/URL немає. Новий held-out inference у цьому кроці не повторювали; попередній реальний невдалий run збережено.

Основні фактично виконані локальні команди (з кореня; Python із HW2 venv):

```powershell
.\hw2\.venv\Scripts\python.exe -m evals.hw2.ci prepare
.\hw2\.venv\Scripts\python.exe -m evals.hw2.ci profile
.\hw2\.venv\Scripts\python.exe -m evals.hw2.ci negative-test
.\hw2\.venv\Scripts\python.exe -c "from evals.hw2.ci import retrieval; retrieval()"
.\hw2\.venv\Scripts\python.exe -m unittest discover -s evals/hw2/e2e_tests -q
.\hw2\.venv\Scripts\python.exe -m unittest discover -s evals/hw2/scoring_tests -q
.\hw2\.venv\Scripts\python.exe -m compileall -q evals/hw2/ci.py scripts/hw2-collect.py
& 'C:\Program Files\Git\bin\bash.exe' -n scripts/hw2-ci.sh
git diff --check
```

Перша disposable перевірка виявила відсутність `packing.included_ids` у тестовій fixture; додано порожній список, повтор пройшов. Це виправлення допоміжної перевірки, не зміна production scorer чи benchmark. YAML перевірено локальним PyYAML 6.0.4; він не додається до HW2 runtime lock.

## Перед публікацією

[Локальні докази перевірок](../results/hw2/ci_validation_20261130/local_checks.json), [реальний retrieval report](../results/hw2/ci_validation_20261130/retrieval.json), [список 200 попередніх HW2 файлів-кандидатів для review](HW2_CI_PREREQUISITES.txt). Список не є командою автоматичного staging: він включає історичні артефакти, залежності протоколу й поточні матеріали; reviewer має вибрати потрібні. Нові CI-файли перелічено нижче окремо.

Наразі `hw2/`, `evals/`, `data/hw2/`, `prompts/hw2/` і HW2 results у робочому дереві ще не tracked. Сам workflow без них не відтворюється й коректно впаде. Треба включити до review/commit відповідні HW2 sources, lock, frozen manifests, approved HTML/Markdown, reviewed labels, freeze/runtime та calibration provenance/strategy/protocol artifacts. Ваги, indexes, downloaded PDFs і transient CI reports лишаються ignored. `.gitattributes` зберігає frozen bytes; для shell/workflow явно LF.

Зміни цього кроку: workflow; `evals/hw2/ci.py`; `scripts/hw2-ci.sh`, `scripts/hw2-collect.py`; два вузькі правила `.gitignore`; LF rules `.gitattributes`; ця документація та progress. Нічого не staged, committed або pushed. Не використовуйте `git add -A`: у дереві є сторонні видалення PDF та зміни HW1. Наступна дія — переглянути diff і повний HW2 prerequisite file list, вибірково підготувати commit, потім перевірити справжній Actions run за його URL. Червоний quality gate виправляється роботою на development/calibration, не зниженням порогів.

Офіційні довідки: [checkout permissions](https://github.com/actions/checkout), [Ollama Docker](https://docs.ollama.com/docker), [Ollama v0.40.13](https://github.com/ollama/ollama/releases/tag/v0.40.13).

## Перший remote запуск і виправлення · 30.11.2026

Commit `fda382382a89500b62d72a6064caef00e3979abd` опубліковано на `hw2-rag-evals`. [Фактичний Actions run 46467843504](https://github.com/Born2BeGreeN/r_d_course_DM_Assistant/actions/runs/46467843504) завершився **failure**, діагностичний artifact `hw2-46467843504-1` завантажено. Checkout, locked dependencies, clean corpus/index build, Docker та model pull пройшли; зупинка на profile: `Cached Ollama manifest checksum differs`. Held-out inference не розпочався. Це інфраструктурний дефект перевірки, не нове вимірювання низької якості.

Причина: Ollama 0.40.13 зберігає local wrapper manifest із власним SHA-256, який посилається окремим layer на canonical registry manifest. Runtime model digest відповідає canonical bytes. На перевіреній локальній моделі wrapper SHA `cd232a7a8d590449a99eb8fe29b614ef9bf3624d2d17faa496e1135ba4188be0`, canonical digest — незмінний `357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b`.

Виправлена перевірка приймає direct manifest або wrapper лише за умови точного expected canonical hash, повної рівності effective config/layers і перевірки SHA-256/size усіх blobs. Довільне посилання на потрібний digest не проходить. Шість targeted tests (direct/wrapper, wrong ref, changed layers, corrupt weight/manifest) та перевірка справжнього локального cache пройшли. Gold, thresholds, model digest і calibrated runtime не змінено. Повторний remote run оцінюється окремо; цей failed run не перезаписується.


## HW2: актуальний remote run · 01.12.2026

[GitHub Actions 46543571118](https://github.com/Born2BeGreeN/r_d_course_DM_Assistant/actions/runs/46543571118) для commit `78362c2dc909eda457cf2fed0343c60bf2c46865` завершився **failure / grade_failed / exit 1**. Реальне виконання поточного answer_v8 / protocol v4: **generated 20/20, scored 20/20, answer errors 0, judge errors 0, infrastructure failures 0**. Це новий clean-run результат; попередні локальні й remote вимірювання збережено.

Факти **7/19**, expected citation coverage **11/19**, answerable coverage **11/15**, wrong abstentions **4/15**, correct abstentions **5/5**, held-out retrieval **18/19**, structural citations **14/14**, judge faithfulness **2/32**. Binary judge дав 17/20 pass, але його calibration agreement **11/14** нижче порога; це не 85% людськи підтвердженої правильності. Не пройдено **шість quality thresholds**, gold і пороги незмінні. API charge $0; compute monetary cost не виміряна.

[Повні метрики, retrieval comparison, три фактичні помилки, provenance та висновки](HW2_REMOTE_RUNS.md). Технічне execution виправлено; повнота відповідей і надійність judge потребують подальшої роботи на development/calibration. Повторно схвалювати наявні gold labels не потрібно. Історичні pending-нотатки вище описують стан на момент відповідних етапів.

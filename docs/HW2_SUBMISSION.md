# HW2: перевірка здачі та публікація · 30.11.2026

**Статус: deliverables підготовлено до review; quality gate не пройдено, remote CI pending.** Гілка `hw2-rag-evals`, HEAD перед цим кроком `f38dcc676318b145010983017b5b4cc31f511662`. Нових commits/push немає. [Підсумковий звіт](../REPORT.md#hw2-report), [quickstart](../README.md#hw2-quickstart).

## Checklist за рубрикою 40 балів

Це mapping доказів до вимог, **не самоприсвоєна оцінка**. Ваги взято з наданого плану HW2: 10+10+8+10+2.

| Частина / максимум | Реально виконано та evidence | Що лишається |
|---|---|---|
| Корпус і chunking — **10** | 33 logical PDF/HTML documents, 34 editions, 949 chunks; acquisition/hash/provenance, structure/flags, dedup aliases, fixed vs section порівняння на обох форматах, stable IDs/round-trip. [Sources](../data/hw2/sources.jsonl), [comparison](../results/hw2/corpus_v2_20261129/chunking_comparison.json), root README | Extraction ambiguities не усунено всі; clean network acquisition на чистій ОС ще не перевірено. Inputs/manifest мають потрапити до review/commit |
| Індекс і пошук — **10** | CPU E5/Qdrant + BM25/RRF + справжній CrossEncoder, exact filters/version isolation; 12 reviewed questions, 3 modes k=5, per-question ranks/latency. [36-query report](../results/hw2/ci_validation_20261130/retrieval.json) | Small curated development set; cutoff не калібровано на unanswerable retrieval; reranker дорожчий за latency |
| RAG-відповіді — **8** | Exact packed evidence, budgets/telemetry, document/section/page/anchor citations, refusal, versioned prompts/changelog; [реальний demo](../results/hw2/answers/20261130T161743Z_bedd7789.json) | Coverage 3/15, багато хибних відмов/неповноти, semantic-support слабкий; працездатність demo не є доказом загальної якості |
| Evals у CI — **10** | 20 approved held-out (12 ordinary/4 trap/4 no_answer; answerability 15/5), 14 real human calibration verdicts, deterministic/semantic scorers, thresholds до outcomes, 5 фактичних помилок у REPORT; [workflow](../.github/workflows/hw2-evals.yml) | **Gate incomplete**, 19/20 scoring, 3 answer errors, 1 judge error, 6 quality failures; **GitHub run pending**, немає URL. 12/14 calibration agreement — tuning, не independent validation |
| Репозиторій — **2** | README/REPORT українською, independent lock, downloader, one-command post-setup demo, secrets ignored, explicit staging list | Публікація HW2 commit і фактична remote перевірка pending. Visibility не змінювали й поточну public visibility не перевіряли |

- [x] Усіх labels стосуються реальні людські approvals; ans16 від 30.11.2026. Після outcomes еталони/пороги не редагувалися.
- [x] REPORT доповнено окремою HW2 секцією; попередні HW1 bytes/links збережено, historical outputs не перезаписано.
- [x] Жодного платного profile для HW2 не вимірювали; $/1000 paid answers не вигадано. Local API $0, compute не безкоштовний.
- [ ] Переглянути diff і limitations, вибірково commit/push, після цього перевірити run URL та artifact logs.
- [ ] Фінальний курс-chat message надсилає власник; агент нічого не надсилав.

## Фактично виконані перевірки цього кроку

1. `uv run --project hw2 --locked python -m hw2 demo` через локальний `.tools/bin/uv.exe`: exit 0, справжній qwen answer із cited chunk. Run `20261130T161743Z_bedd7789`.
2. Ізольована копія `.tools/hw2-cleanstart-20261130T161919Z`: **спочатку немає індексу, `.env` і venv у копії**; запущено `python -m evals.hw2.ci prepare`, `profile`, `python -m hw2 demo`, усі exit 0. Перебудовано індекс, run `20261130T162009Z_9e980d88`. [Receipt](../results/hw2/submission_20261130/cleanstart.json), [answer trace](../results/hw2/submission_20261130/cleanstart-answer-20261130T162009Z_9e980d88.json). Використано наявний Python environment, verified copies inputs/weights і чинний loopback Ollama. Це **не pristine OS, не fresh network downloads і не Docker/Actions run**.
3. `python -m unittest discover -s evals/hw2/answer -q` — 12; `answers` — 9; `scoring_tests` — 13; `e2e_tests` — 11. Разом **45 passed**, без моделей у tests. Вивід blocked ans16 із unit fixture є негативним тестом, не статусом reviewed corpus.
4. `python -m evals.hw2.ci negative-test`: disposable поганий score → реальний child exit **1**; incomplete metrics → grade exit **2**. Production thresholds не змінено. Підсумкові метрики існуючого genuine held-out run перераховано офлайн, gate лишається incomplete/2; нового held-out batch цього кроку немає.
5. Read-only **HW1 archived-output review**: усі 240 result files збігаються зі SHA-256 frozen matrix, 240 unique identities, 229 succeeded / 11 failed. [Receipt](../results/hw2/submission_20261130/hw1_archived_review.json). HW1 API/CLI, root lock, labels і artifacts не змінено; старий paid launcher, генерацію й повторну evaluation не запускали.
6. Внутрішні Markdown links перевірено на наявність target/anchor; `git diff --check`; protocol/freeze hashes, course artifact inventory та allowlist paths перевірено. [Фінальна локальна перевірка](../results/hw2/submission_20261130/verification.json). External publisher URLs мають checksum downloader; їх повне повторне завантаження/доступність усіх зовнішніх історичних URLs цього кроку не перевіряли.

Команди unit checks запускалися через `.\hw2\.venv\Scripts\python.exe`. Тимчасові helper scripts `.tools/hw2_submission_cleanstart.py` та `.tools/finalize_hw2_submission.py` працюють тільки з новими artifacts/документацією; не є runtime/benchmark pipeline. Clean-run Linux команда і requirements: [HW2_CI.md](HW2_CI.md).

## Що поліпшувати далі

Почати з втрати retrieved evidence у packer та невиконання contracts answer/verifier/atomic judge на development/calibration. Залишити старий fail видимим, version prompts/protocols, перевірити правильні відмови й повноту multi-fact відповіді. Після використання held-out помилок для tuning потрібен новий незалежний набір. Не виправляти схвалені labels, не знижувати thresholds для green. Remote job може також виявити network/runtime/resource проблеми; вони окремі від уже виміряних quality failures.

## Мінімальні git-команди після вашого review

[HW2_SUBMISSION_FILES.txt](HW2_SUBMISSION_FILES.txt) — точний allowlist для цього submission: HW2 код/approved public inputs/labels/provenance/results/CI/docs, root README/REPORT та ignore/LF rules. У ньому немає старих deleted PDFs, сторонніх golden/.vscode змін, `.env`, weights/index binaries чи downloaded PDFs. Попередній inventory-кандидат `HW2_CI_PREREQUISITES.txt` не є staging-командою; використовуйте саме submission allowlist.

З кореня у PowerShell, переконавшись, що branch саме `hw2-rag-evals` і в staged area немає сторонньої роботи:

```powershell
git status --short
git branch --show-current
git add --pathspec-from-file=docs/HW2_SUBMISSION_FILES.txt
git diff --cached --check
git diff --cached --stat
git commit -m "Complete HW2 RAG deliverables and local evaluation CI"
git push -u origin hw2-rag-evals
```

Не використовуйте `git add -A` і не змінюйте visibility. Push авторизуєте й виконуєте після review; тут його не виконано. Після push відкрийте Actions/PR, перевірте фактичний URL/status і reports; тільки тоді можна стверджувати, що remote job запускався. Known fail не слід приховувати перед здачею. Повідомлення в чат курсу залишається вашою дією.

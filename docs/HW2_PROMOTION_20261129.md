# Lantern Quay promotion · 29.11.2026

Результат: 34 PDF/HTML редакції, 33 логічні документи, 949 чанків. Дві редакції Lantern Quay — один новий логічний документ, шість чанків. Попередні 943 чанки, HTML-байти, 19 approvals та historical results збережені. Повторна збірка стабільна, normalized offsets усіх чанків проходять round-trip. Стара генерація корпусу/коду/labels збережена з SHA-256 receipt у `data/hw2/corpus_snapshots/pre_lantern_20261129/`.

## Змінені файли цього кроку

- `hw2/ingest.py`, `retrieval.py`, `answer.py`, `answer_set.py`: version-aware metadata, lookup, scope і новий strategy/index binding.
- `data/hw2/sources.jsonl`, `manifest.jsonl`, `chunks.jsonl`: дві approved редакції та їхні фактичні чанки.
- `evals/hw2/answers/candidates.jsonl`, `source_lock.json`, `validation.json`, `WORKSHEET.md`, `test_dataset.py`, `README.md`: лише ans16 переприв’язано, review pending; 19 approved labels незмінні.
- `evals/hw2/check_lantern_versions.py`, `evals/hw2/e2e.py`, `evals/hw2/policies/run_protocol_v2.json`: перевірки й новий protocol; thresholds_v1 незмінний.
- `results/hw2/corpus_v2_20261129/`: promotion, mapping, coverage, chunking comparison, strategy та справжні retrieval traces.
- `results/hw2/e2e_v2/20261129T005302Z_3ea2d6a5/report.json`: blocked preflight, 0 answer/judge calls.
- `docs/HW2_PROGRESS.md`, `HW2_E2E.md`, `HW2_RETRIEVAL.md`, `HW2_ANS16_REVIEW.md`, цей звіт.

HW1 API/CLI, root lock, PDFs та сторонні робочі зміни не редагувалися. Немає push. Тимчасові локальні скрипти міграції зберігаються в ignored `.tools/`; повторювана штатна збірка доступна через ingestion/retrieval CLI.

## Фактично виконані команди

Команди запускалися з кореня репозиторію через локальний Python та uv.

```powershell
.\hw2\.venv\Scripts\python.exe .tools/promote_lantern.py
.\hw2\.venv\Scripts\python.exe -m hw2.retrieval build
.\hw2\.venv\Scripts\python.exe .tools/map_lantern.py
.\hw2\.venv\Scripts\python.exe -m hw2.answer_set
.\hw2\.venv\Scripts\python.exe -m hw2.ingest --verify
.\hw2\.venv\Scripts\python.exe -m evals.hw2.check_lantern_versions
.\hw2\.venv\Scripts\python.exe -m unittest discover -s evals/hw2/answers -q
.\hw2\.venv\Scripts\python.exe -m unittest discover -s evals/hw2/answer -q
.\hw2\.venv\Scripts\python.exe -m unittest discover -s evals/hw2/e2e_tests -q
.\.tools\bin\uv.exe run --project hw2 --locked python -m evals.hw2.e2e
git diff --check
```

Результати: 9 + 12 + 11 тести успішні; 13 реальних retrieval scopes і стабільний повтор успішні. Initial preservation assertion виявив зайве додавання metadata до старих HTML rows; виправлено до запису активних chunks. Фінальний promotion receipt підтверджує незмінність старих rows та повторну збірку. Проміжний локальний index старого корпусу не обраний і не є результатом нового корпусу.

E2E report має exit_code=2: бракує тільки `ans16` human review та reviewed freeze. Метрик якості немає. Пошуковий probe був загальним, без held-out питання. Моделі embedding/reranker виконувалися локально; зовнішня API-плата $0, compute не безкоштовний і його ціну не вимірювали.

## Наступна дія

[Переглянути остаточний ans16 і повідомити рішення з датою](HW2_ANS16_REVIEW.md). Далі можна записати справжній approval, freeze і запустити E2E. Пороги та еталони не підганяються під результат.

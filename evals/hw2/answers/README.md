# Held-out answer test · кандидати, не затверджений тест

**Стан на 30.11.2026:** усі 20 записів схвалені власником. Остаточне рішення щодо ans16 зафіксовано у [human_review_20261130.json](human_review_20261130.json). Створено [freeze.json](freeze.json) та runtime.jsonl; hashes еталонних полів усіх 20 питань не змінено. Повторювати review або команду freeze не потрібно. Нижче збережено історію підготовки; актуальний результат E2E наведено у [HW2_E2E.md](../../../docs/HW2_E2E.md).

**Оновлення 29.11.2026:** технічне включення Lantern Quay 1.0/2.0 завершено. Новий корпус PDF/HTML: **34 редакції, 33 логічні документи, 949 чанків**. Старі 943 чанки незмінні. ans16 тепер має справжній chunk ID; залишилися тільки його остаточний human review і наступний freeze. Ваші 19 інших approvals і 14 calibration verdicts збережені. Фінальну якість ще не виміряно.

[Що саме переглянути зараз](../../../docs/HW2_ANS16_REVIEW.md).

20 записів у `candidates.jsonl`: ans01–ans12 ordinary, ans13–ans16 trap, ans17–ans20 no_answer. Очікувана answerability задана окремо: 15 answerable / 5 unanswerable. ans13/14/16 — пастки з відповіддю; ans15 — пастка з відмовою. Пастка не є синонімом unanswerable.

Це набір для майбутнього фінального запуску, а не для підбору промпту. Жодного held-out запитання не передано моделі або пошуковому двигуну. Відповіді виведено з перевірених байтів першоджерел, normalized spans та frozen chunk IDs, не з рейтингу retrieval. `expected_evidence` — об’єднання доказів facts; `alternative_chunk_ids` означає альтернативні перекривні чанки одного факту. Два різні facts можуть мати той самий supporting span, наприклад початок і тривалість ефекту. Не рахувати альтернативи окремими фактами.

## Що переглянути

Відкрийте [WORKSHEET.md](WORKSHEET.md). Зараз лише для **ans16** (інші 19 схвалені):

1. Перевірте українське питання, реалістичність scope і відсутність семантичного дублювання з 12 retrieval development questions та трьома попередніми answer smoke questions. Для ans03 і ans06 scope порожній: документ не додається з gold. Для ans13 користувач явно обмежує відповідь The Sky-Blind Spire, а At the Hour of Death згадує як помилкову аналогію.
2. Перегляньте оригінальний PDF/HTML, а не лише витяг; звірте essential facts, aliases, сторінку/anchor, цитату та answerability. OCR/column flags у corpus можуть потребувати візуальної перевірки. Для no-answer і ans15 перевірте повний заявлений scope: `absence_search` містить хеші, розмір повного тексту, терміни, всі збіги й контексти та пояснення. Відсутність буквального збігу не є автоматичним доказом відсутності факту.
3. Внесіть виправлення до `candidates.jsonl`, повторно запустіть валідатор, отримайте актуальний record_sha256. Після справжнього перегляду змініть лише відповідний `review`: `status: approved`, `reviewer: ваше ім’я`, `reviewed_on: YYYY-MM-DD`, `record_sha256: хеш із worksheet/validation.json`. Можна залишити `pending` або поставити `rejected`. Автоматичної команди «схвалити всі» немає. Зміна labels після review робить старий хеш недійсним.

## Остаточний перегляд ans16

Дві редакції першої авторської DM-нотатки Lantern Quay створені за допомогою AI та схвалені власником 28.11.2026. Це вигаданий світ і явно позначена авторська зміна правила, не офіційна історія чужого твору. 29.11 обидві редакції включено до sources/manifest/chunks та робочого індексу. Спільний document_id не робить редакції взаємозамінними: 1.0 — superseded, 2.0 — current із взаємним посиланням. Байти HTML і hash-bound approvals збережено; напис pending усередині HTML є історичним.

ans16 має реальний chunk `chunk_a370505aa2bc3935cdcf0dee`, очікує одну бурштинову лампу за версією 2.0 та залишається pending. [Коротка інструкція перегляду](../../../docs/HW2_ANS16_REVIEW.md). Решту 19 питань повторно схвалювати не потрібно. `staged_sources.json` збережено як історію підготовки; поточні джерела містяться у `data/hw2/sources.jsonl`.

## Валідація та майбутнє заморожування

З кореня репозиторію, без моделі й мережі:

```powershell
$env:Path = "$PWD\.tools\bin;$env:Path"
uv run --project hw2 --locked python -m hw2.answer_set
uv run --project hw2 --locked python -m unittest discover -s evals/hw2/answers -v
```

`validation.json` і worksheet — відновлювані звіти, не схвалення. Валідація кандидатів успішна навіть за pending; `--freeze` має завершуватися помилкою до справжнього review та усунення corpus blocker:

```powershell
uv run --project hw2 --locked python -m hw2.answer_set --freeze
```

Після виконання вимог `--freeze` створить нові `freeze.json` та `runtime.jsonl` і зафіксує dataset SHA-256, actual runtime index fingerprint, selected strategy, reranker revision, qwen model digest, prompt/code hashes і budgets. Перезапис наявного freeze заборонено. **Зараз freeze/runtime не створено.** source_lock та proposed_record_hashes — робочі хеші перевірки, не фінальне заморожування.

## Розділення даних

`hw2.answer_runtime.RuntimeQuestion` приймає тільки question і scope. `invoke` передає генератору лише ці два значення. Повний evaluation record, expected_answer, review та довільні поля scope відхиляються. CLI також проходить цей інтерфейс. Spy-тест для всіх 20 записів підставляє секретні gold/manual sentinels і доводить, що вони не передаються генератору. Це перевірка потоку даних, не OS sandbox: довільний Python-код у спільному workspace теоретично може читати файли. Генератор не імпортує dataset builder/validator; майбутній runner має завантажувати тільки runtime export для генерації та з’єднувати labels після неї.

Judge calibration створено; 14 ручних verdicts заповнені та перевірені (див. docs/HW2_E2E.md). Окремий `evals/hw2/judge_calibration/registry.json` явно фіксує це, а майбутні inputs мають реєструватись там або у JSONL цього каталогу. Валідатор перевіряє неперетин із ними, retrieval development і зафіксованими попередніми smoke questions. Точний normalized duplicate та повтор development evidence автоматично блокуються; змістові перефразування остаточно перевіряє людина. Ці held-out records не можна використовувати для калібрування судді чи наступних правок промпту.

## Фактично виконано

Перевірено branch/HEAD/status та AGENTS.md, прочитано corpus, development labels і код. Побудовано кандидатів через `python evals/hw2/answers/build_candidates.py`. Виконано `python -m hw2.answer_set`, `python -m unittest discover -s evals/hw2/answers -v`, CLI `--help` і негативний запуск `python -m hw2.answer_set --freeze`. Початковий негативний scope-тест знайшов TypeError для null scope-origin; помилку виправлено, фінальні 9 тестів пройшли. Freeze коректно заблокований. Модельних викликів, платних API, push та позначення human approval не було.

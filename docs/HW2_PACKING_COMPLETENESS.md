# HW2: packing і повнота на development даних · 01.12.2026

Цей крок використовує лише 14 питань із calibration registry: 12 retrieval-development питань із 19 еталонними фактами та 2 негативні контролі. Held-out ans01–ans20 для налаштування чи inference не використовуються. Новим відповідям не присвоєно старі людські verdicts: ті оцінки стосуються інших, зафіксованих answer logs.

## Остаточний виміряний результат

[Свіжий v8 run 20261130T234714Z_v8_2968ed41](../results/hw2/development/20261130T234714Z_v8_2968ed41/report.json) і [перевірене порівняння з v5](../results/hw2/development/comparison_20261130T235743Z_ef0b989d.json):

| Метрика | Baseline v5 | Поточний v8 |
|---|---:|---:|
| Повністю виконані development записи | 14/14 | 14/14 |
| Exact fact matches | 2/19 (10,53%) | **7/19 (36,84%)** |
| Answerable coverage | 5/12 (41,67%) | **8/12 (66,67%)** |
| Wrong abstentions | 7/12 | **4/12** |
| Expected document/section citation coverage | 6/19 | **10/19** |
| Правильні негативні відмови | 2/2 | **2/2** |
| Execution / structural errors | 0 / 0 | **0 / 0** |
| Факти у retrieved / packed context | 19/19 / 19/19 | 19/19 / 19/19 |

Висновок обмежений: повнота зросла на цьому development-наборі, але вона все ще низька. Покращення не можна приписати лише packing: одночасно змінені каталог spans, selection і verifier. Поточні результати — зі свіжого повного v8-прогону, не вибір найкращих відповідей із попередніх спроб.

Повтор нестабільний: для cal_dev02 сім model requests у v7 і v8 мали однакові user/system/schema/settings; чотири raw responses відрізнялися. Digest моделі й temperature=0 не дали побайтової повторюваності. Тому попередні 10/19 у v7 не видаються за результат поточного v8.

Реальні приклади:

| Запис | Очікуване та спостережене | Джерело й імовірна причина |
|---|---|---|
| cal_dev01 | Square означає freight, circle — passenger. Було 0/1, стало 1/1. | `dm_redwater_nell_vey`, anchor `second-bell-crossing`: окремі точні clauses разом передають обидва значення. |
| cal_dev10 | Wooden beetle — wedge III, clear glass spider — wedge IV. Було 0/2, стало 2/2. | `trilemma_55`, chunk `chunk_391403723c14f5108a7269b6`: тепер збережені непунктовані пункти списку. |
| cal_dev02 | Red canvas medicine satchel і Nell як єдина людина в човні. Поточний результат — помилкова відмова, 0/2. | Facts є в `second-bell-crossing`; verifier залишив лише заголовок, який shape guard правильно прибрав. Втрата сталася при semantic verification, а не retrieval. |
| cal_dev06 | Умови приватного прослуховування та хто чує звук без стаканчика. Відповідь містить фонові фрази про Orris, 0/2. | `dm_witchlight_borrowed_echo_booth`: selection/verifier прийняли нерелевантні фрази; exact citations цього не виправляють. |
| cal_dev12 | Належність до Gyud за замовчуванням. **Регресія 1/1 → 0/1**, тепер відмова. | Еталонний span присутній у packed context; verifier відкинув усі selected claims. |

Повні references, quotes, packed contexts та rejected verdicts є в per-case answer logs, на які посилається comparison JSON. Дані й labels не редагувалися для покращення цих чисел.

Вартість baseline generation: 55 локальних calls, 46 136 input / 3986 output tokens, 156,66 с. Поточний v8: **84 calls, 61 604 input / 6345 output tokens, 598,45 с**. Це фактичні wall times окремих запусків, не контрольований latency benchmark. Зовнішня API-плата — $0; енергію/амортизацію compute не оцінювали. Покращення повноти коштує більше локального часу.

Runtime просунуто на v8; [freeze_v4](../evals/hw2/answers/freeze_v4.json) і [run_protocol_v4](../evals/hw2/policies/run_protocol_v4.json) фіксують код, prompts, 4000-byte evidence cap, max 6 claims і development evidence. Старі freezes, gold, approvals та thresholds збережені. **Новий held-out v4 run ще не виконувався**; попередні 20/20 стосуються v3.

## Незмінний judge та інтеграція

[Judge run 20261130T235745Z_99c348bb](../results/hw2/development/20261130T234714Z_v8_2968ed41/judge_20261130T235745Z_99c348bb.json) оцінив **14/14** нових відповідей, eval errors **0**. Binary pass **12/14**, faithfulness **2/30 supported/assessed claims (6,67%)**. Ці результати суперечливі: binary judge прийняв відмови cal_dev02 і cal_dev11 на answerable-питаннях. Це очевидні порушення його рубрики; нові human labels на цій підставі не створювалися. Оцінку 12/14 не можна представляти як підтверджену правильність відповідей. Рубрики, модель і settings judge у цьому кроці не змінювалися.

Judge: 59 локальних calls, 33 877 input / 3250 output tokens, 295,44 с, API $0. Старе agreement 11/14 із реальною людиною лишається чинним історичним вимірюванням того самого judge profile; це не нова калібровка на нових answers.

Основний post-setup CLI реально виконав `uv run --project hw2 --locked python -m hw2 demo` через локальний `.tools/bin/uv.exe`, exit **0**. [Trace 20261201T000326Z_4bec64f2](../results/hw2/answers/20261201T000326Z_4bec64f2.json): `answered`, точна цитата «The square beside the ledger entry means freight;», chunk `chunk_c347c9b872119b746e2e133b`, HTML anchor `second-bell-crossing`.

Офлайн: 74 targeted tests у `answer`, `answers`, `scoring_tests`, `e2e_tests`, `ci_tests`, `execution_tests`, `packing_tests`; round-trip для wrapped PDF/list/table spans, scope leakage, budget logs, unknown IDs, semantic rejection і збереження execution-error flags. Preflight v4 підтверджує frozen hashes та існуючі approvals без held-out inference. Comparison перевірив однакові runtime питання/scopes і retrieved chunk IDs, відтворив deterministic scores та перевірив усі generation budgets.

`python -m evals.hw2.ci profile` також реально завершився exit 0: локальний Ollama/model digest і незмінна calibration сумісні з поточним профілем. Це перевірка передумов, не підтвердження remote CI або якості. Звірено незмінність gold, thresholds, human reviews, corpus, strategy, root lock, HW1 REPORT і provider з Git HEAD. Перевірено локальні посилання та `git -c core.whitespace=cr-at-eol diff --check`.

**Що робити вам:** для цього кроку нічого встановлювати, запускати чи повторно заповнювати не потрібно. Технічне покращення завершено; наступна окрема проблема — надійність verifier/judge і решта неповних відповідей. Після цього потрібна нова фінальна held-out/CI перевірка. Зміни локальні на `hw2-rag-evals`, без commit/push або нового GitHub Actions run. Пороги не знижені; зелений CI не заявляється.

## Діагностика та зміни

Базовий [v5 run](../results/hw2/development/20261130T232602Z_v5_09cf72c5/report.json): факти **2/19**, answerable coverage **5/12**, правильні негативні відмови **2/2**, execution/structural errors **0**. Усі **19/19** фактів уже були в packed context. Основні втрати — вибір неправильних spans і verifier, який вимагав від одного claim відповісти на все складене питання.

- Packing перевіряє повний бюджет реального selection payload, schema, framing та output. Незмінне вікно 8192; output reserve 768. Evidence cap — **байти UTF-8 як консервативна верхня межа токенів**, а не виміряна кількість tokenizer tokens. Перевіряються actual input-token telemetry та skips/overflows кожного виклику.
- Частково перекривні chunks з новими facts зберігаються; повністю вкладені spans не дублюються, лишається alias trail. Більший chunk може замінити вкладений лише якщо повністю покриває його і влазить у бюджет. Scope, document/version і retrieval top-5 незмінні.
- Каталог зберігає точні PDF-переноси, пункти списків та табличні рядки без фінальної крапки. Кожен span має точні offsets та chunk ID; нового тексту джерел не створюється.
- Selection спочатку пояснює вибір, потім обирає до шести точних IDs для всіх частин оригінального питання. Жодних gold facts у runtime inputs. Verifier дозволяє claim відповідати на одну запитану частину; support, relevance, atomicity і names preservation залишаються обов’язковими.
- Окрема deterministic assertion-shape перевірка відкидає голі заголовки, headers таблиць та обірвану прозу. Вона нічого не додає і не є доказом entailment. Всі відкидання журналюються; реальна execution error не маскується під коректну відмову.

Відхилений [v6 pilot, 3 питання](../results/hw2/development/20261130T232859Z_v6_abc5b1c1/report.json) збережено: модель додавала незапитані підпитання. Цей planner не використовується у фінальному runtime. Остаточний selection працює з незмінним оригінальним питанням.

## Порівняння бюджетів

На тих самих реальних retrieved candidates, без нових model calls, 2000 байт пакують сумарно 37 chunks, 4000 — 49; **обидва варіанти покривають 19/19** еталонних фактів. Отже, розширення контексту саме по собі не дало додаткового покриття доказів на цьому наборі.

[v7 / 4000 run](../results/hw2/development/20261130T233128Z_v7_a7b5785f/report.json): **10/19** exact fact matches, **14/19** expected citation coverage, **9/12** answerable coverage, **2/2** правильні відмови, execution/structural errors **0**. Залишаються неповні відповіді та зайві claims. На цих 14 реальних logs assertion-shape guard офлайн відкинув 5 непридатних фрагментів без втрати matched facts; це deterministic replay, не новий model run.

Правило development-вибору зафіксоване до завершення другого бюджетного прогону: нуль execution/structural errors, 2/2 негативні контролі, coverage не нижче baseline; максимізувати exact fact matches, при рівності обрати менший evidence cap. Це правило вибору implementation, **не зміна CI thresholds**.

[v7 / 2000 run](../results/hw2/development/20261130T233841Z_v7_1c56e77a/report.json): **8/19** exact fact matches, **16/19** expected citation coverage, **10/12** answerable coverage, **2/2** правильні відмови, errors **0**. [Перевірене порівняння та вибір](../results/hw2/development/comparison_20261130T234712Z_78f4c4d5.json) обрало **4000 байт** за пріоритетом facts. Менший бюджет дав вищу coverage і locator coverage; більший не виграв за всіма показниками. Це важливий компроміс, а не прихована регресія.

## Відтворення

З кореня після локального setup (Ollama з pinned qwen2.5:3b, перевірені corpus/index/model weights):

```powershell
.\.tools\bin\uv.exe run --project hw2 --locked python -m evals.hw2.development --variant v5
.\.tools\bin\uv.exe run --project hw2 --locked python -m evals.hw2.development --variant v7 --evidence-cap 4000
.\.tools\bin\uv.exe run --project hw2 --locked python -m evals.hw2.development --variant v7 --evidence-cap 2000
.\.tools\bin\uv.exe run --project hw2 --locked python -m evals.hw2.development --variant v8 --evidence-cap 4000
```

Фактично baseline, v6 pilot та v7 ablations запускалися через `.\hw2\.venv\Scripts\python.exe`; остаточний v8 і demo — через locked uv. Також виконано `python -m evals.hw2.compare_development <baseline-report> <candidate-report...>`, `python -m evals.hw2.development_judge <v8-report>`, `python -m unittest discover -s evals/hw2/<test-folder>`, preflight, SHA-256/score/budget/link checks. Повтор кожної команди inference створює нові logs і займає локальний compute.

Кожен запуск створює нову папку, реальні retrieval traces, model inputs/outputs, packed context, offsets, rejections і scores. References приєднуються після generation. `compare_development` перевіряє однакові питання/scopes, порядок retrieved IDs, index/strategy/reference hashes, answer-log hashes, deterministic scores і бюджети. `development_judge` застосовує незмінні binary_v3 та boundaries_v2/faithfulness_v1 лише до development outputs; human labels не надсилаються моделі.

Ідентифікатори папок використовують UTC, тому дата `20261130` у run ID відповідає виконанню 01.12 за Europe/Kiev.

## Обмеження

Exact phrase/alias match вимірює відтворення еталонних фраз; structural citations і правильний locator не доводять семантичну правильність. Модель іноді приймає фонові твердження або відкидає потрібні факти. Детермінований shape guard не виправляє неповне читання чи неправильний суб’єкт. У judge binary_v3 залишається попереднє agreement 11/14, нижче 80%, та same-model bias. Нових людських оцінок не вигадано. Цей development-набір повторно використовується для tuning; він не є незалежним фінальним тестом.

Пороги, gold, human reviews, frozen corpus, embeddings, retrieval strategy і HW1 не змінюються. Платні API не використовуються; локальний compute має вартість, яку не вимірювали. Новий held-out результат і зелений remote CI цим кроком не заявляються.


## HW2: актуальний remote run · 01.12.2026

[GitHub Actions 46543571118](https://github.com/Born2BeGreeN/r_d_course_DM_Assistant/actions/runs/46543571118) для commit `78362c2dc909eda457cf2fed0343c60bf2c46865` завершився **failure / grade_failed / exit 1**. Реальне виконання поточного answer_v8 / protocol v4: **generated 20/20, scored 20/20, answer errors 0, judge errors 0, infrastructure failures 0**. Це новий clean-run результат; попередні локальні й remote вимірювання збережено.

Факти **7/19**, expected citation coverage **11/19**, answerable coverage **11/15**, wrong abstentions **4/15**, correct abstentions **5/5**, held-out retrieval **18/19**, structural citations **14/14**, judge faithfulness **2/32**. Binary judge дав 17/20 pass, але його calibration agreement **11/14** нижче порога; це не 85% людськи підтвердженої правильності. Не пройдено **шість quality thresholds**, gold і пороги незмінні. API charge $0; compute monetary cost не виміряна.

[Повні метрики, retrieval comparison, три фактичні помилки, provenance та висновки](HW2_REMOTE_RUNS.md). Технічне execution виправлено; повнота відповідей і надійність judge потребують подальшої роботи на development/calibration. Повторно схвалювати наявні gold labels не потрібно. Історичні pending-нотатки вище описують стан на момент відповідних етапів.

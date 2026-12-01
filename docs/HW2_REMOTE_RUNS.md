# HW2: перевірені GitHub Actions runs

Оновлення 01.12.2026. Цей журнал відокремлює фактично спостережені remote runs від локальних вимірювань. Попередні результати не перезаписуються; artifacts архівуються оригінальними JSON bytes із SHA-256 та GitHub provenance.

## Поточний runtime

Commit **`78362c2dc909eda457cf2fed0343c60bf2c46865`**, гілка `hw2-rag-evals`: answer_v8, protocol/freeze v4, binary_v3, boundaries_v2/faithfulness_v1. Normal commit/push містив 129 перевірених HW2-файлів; видалення старих PDF, сторонні зміни, keys, weights та index binaries не включалися. Перед push пройшли 74 offline tests, frozen-hash/review/corpus preflight і точне порівняння staged bytes з перевіреними файлами.

[Run 46543571118](https://github.com/Born2BeGreeN/r_d_course_DM_Assistant/actions/runs/46543571118), event `push`, attempt 1: **completed / failure**. Спостережений інтервал 01.12.2026 00:14:42–00:56:26 UTC (02:14:42–02:56:26 Київ). Clean runner виконав поточні retrieval, generation і judge calls; це не reuse старих відповідей. Setup та upload artifacts успішні; quality gate завершився **grade_failed / exit 1**, infrastructure failures відсутні.

[Повний report v4](../results/hw2/e2e_v4/20261201T001806Z_f44f099a/report.json), [provenance](../results/hw2/remote/46543571118/provenance.json), [offline consistency](../results/hw2/remote/46543571118/consistency.json), [gate](../results/hw2/remote/46543571118/gate.json). Artifact `15440351528`: 756 726 bytes; SHA-256 zip звірено з GitHub API. Оригінальні JSON і 20 answer traces архівовано без переписування; посилання report ведуть до збережених файлів.

## Остаточні remote метрики v4

| Перевірка | Результат | Поріг / висновок |
|---|---:|---|
| Generated / scored | 20/20 / 20/20 | Повне виконання |
| Answer / judge errors | 0 / 0 | Infrastructure failures: 0 |
| Binary answer quality | 17/20 = 85% | ≥80%; ненадійний judge, не human accuracy |
| Essential facts | 7/19 = 36,84% | **FAIL**, ≥80% |
| Expected citation coverage | 11/19 = 57,89% | **FAIL**, ≥90% |
| Held-out retrieval evidence units | 18/19 = 94,74% | ≥90% |
| Answerable coverage | 11/15 = 73,33% | **FAIL**, ≥80% |
| Wrong abstentions | 4/15 = 26,67% | **FAIL**, ≤20% |
| Correct abstentions | 5/5 = 100% | ≥80% |
| Supported / assessed claims | 2/32 = 6,25% | **FAIL**, ≥90%; оцінка judge |
| Structural citation validity | 14/14 = 100% | Не доводить semantic support |
| Calibration agreement | 11/14 = 78,57% | **FAIL**, ≥80% |

Отже, **шість quality failures**, без infrastructure failures. Порожні відповіді не отримують perfect faithfulness. Denominator facts рахує різні потрібні факти; overlapping chunks не подвоюються. Calibration — на попередніх 14 справжніх відповідях із незмінними людськими verdicts: human pass / judge pass 6, human pass / judge fail 0, human fail / judge pass 3, human fail / judge fail 5. Disagreements: `cal_dev02`, `cal_dev04`, `cal_dev11`. Binary_v3 використовує rubric binary_v2; answerer і judge — той самий Qwen2.5:3b, що створює спільний bias. Це слабке calibration, не незалежне підтвердження 85% якості.

### Retrieval на 12 development questions

[Current-code retrieval report](../results/hw2/remote/46543571118/retrieval.json), однакові corpus, filters, k=5; 36 запитів:

| Режим | Macro Recall@5 | Evidence units | MRR@5 | Mean latency, с |
|---|---:|---:|---:|---:|
| dense_only | 1,0000 | 19/19 | 0,8125 | 0,3503 |
| hybrid | 1,0000 | 19/19 | 0,7667 | 0,2687 |
| hybrid_rerank | 1,0000 | 19/19 | 0,8472 | 0,9107 |

Hybrid погіршує MRR порівняно з dense_only; reranker дає найкращий MRR ціною більшої latency. Обраний hybrid_rerank не гарантує повної відповіді: retrieval 18/19 на held-out співіснує з facts 7/19.

### Три фактичні помилки

1. **ans01** — очікується блискучий, але крихкий метал; фактично відмова, facts 0/1. Доказ: The Terrible Salt, PDF p.2, `THE CAUSTIC WATER`, `chunk_780f267111a39d7077c966a3`, «Metal is left gleaming but brittle.» є в supplied context. [Trace](../results/hw2/answers/20261201T001919Z_52a72bf2.json) має `Semantic verifier rejected all claims`: імовірна надмірна відмова semantic verifier, не retrieval miss. Binary judge помилково дав pass і описав цитату, якої у відповіді немає.
2. **ans04** — очікується походження Pasma з Grinvolt і харчування міллю та дощовою водою; відповідь містить лише харчування, facts 1/2. Доказ: The Thwarted Course, PDF p.2, `Pasma, Escapee`, `chunk_7b1aab1006c0628a5419d9ea`. [Trace](../results/hw2/answers/20261201T002606Z_97abdb7e.json). Імовірна втрата одного компонента багаточастинного питання під час selection/verification; обидва факти належать одному chunk. Judge пропустив неповноту.
3. **ans14** — очікується виправлення хибної передумови: Grenna — маріонетка, пришита до стіни. Відповідь цитує лише речі в кімнаті, facts 0/1. Доказ: The Thwarted Course, PDF p.1, `Grenna’s Shop`, `chunk_da1587138f53006d2d0bd871`. [Trace](../results/hw2/answers/20261201T004509Z_4d929528.json). Правильний chunk із нерелевантним реченням: імовірний збій вибору answer span; structural citation pass не дорівнює правильній відповіді. Binary judge знову дав pass.

### Відтворюваність, витрати й висновки

Індекс `9bc57fcd186681ed38f61639c66d63e7a501c67451606c77860560c8ac000ff4`: **33 logical documents, 34 editions, 949 chunks**, PDF+HTML. Inventory містить також два Markdown inputs поза цим frozen index: його 35 documents не слід подавати як indexed count. Model `qwen2.5:3b`, digest `357c53fb659c5076de1d65ccb0b397446227b71a42be9d1603d46168015c9e4b`, Ollama 0.40.13. Profile, fingerprints і service version збережені поруч із provenance.

E2E wall time **2294,27 с**; 97 answer-path calls (75 674 input / 7 170 output tokens), 66 judge calls (39 025 / 3 679). External API charge **$0**, compute monetary cost не виміряна; платний профіль не оцінювали. Workflow загалом тривав близько 41 хв 44 с; це інший інтервал, ніж E2E.

Перехід із попереднього remote: scored **16→20**, answer errors **5→0**, judge errors **4→0**. Це підтверджує виправлення execution; quality gate залишається червоним. Facts 6/19→7/19 і coverage 5/15→11/15 — спостережені різниці, не контрольований доказ впливу лише packing. Faithfulness 2/6→2/32 має інший набір оцінених claims і змінені prompts; не можна трактувати це як ізольовану регресію семантики.

Наступна робота — на development/calibration: перевірити false rejections verifier, покриття всіх частин питання та релевантність selected spans; незалежно покращити judge і перевірити його на нових людських verdicts. Held-out уже спостережений: для незалежного підтвердження подальшого tuning знадобиться новий test set. Не змінювати ці gold labels і не знижувати thresholds. Документаційний follow-up commit не змінює виміряний runtime; його автоматичний Actions run має окремий статус.

## Попередні remote результати

- [46467843504](https://github.com/Born2BeGreeN/r_d_course_DM_Assistant/actions/runs/46467843504), commit `fda382382a89500b62d72a6064caef00e3979abd`: failure до inference через перевірку local Ollama wrapper manifest; виправлення описане в [HW2_CI.md](HW2_CI.md).
- [46469141829](https://github.com/Born2BeGreeN/r_d_course_DM_Assistant/actions/runs/46469141829), commit `8d80deb4bd3276e902bd93efa78693ee30d3246f`: **failure / incomplete / exit 2**. [Оригінальний E2E report](../results/hw2/e2e_v2/20261130T170739Z_4e37eef2/report.json), [GitHub provenance і checksums](../results/hw2/remote/46469141829/provenance.json). Artifact `15402434092`, 479 903 bytes; JSON traces збережені в репозиторії, тому доступні після expiry GitHub artifact.

Попередній remote run мав 20/20 generation records, **16/20 scored**, **5 answer errors**, **4 judge errors**. Binary quality 9/20; exact facts 6/19; expected citation coverage 8/19; answerable coverage 5/15; wrong abstentions 5/15; correct abstentions 5/5; supported/assessed claims 2/6; structural citations 5/5. Retrieval required-unit recall на held-out — 18/19. Ці denominator-и збережені; incomplete cases не вилучені для покращення загальної якості.

У старому run було також шість grade failures. Його calibration agreement — 12/14 для binary_v2; поточний binary_v3 має окрему історичну calibration 11/14. Зміни judge/answer prompts означають, що порівняння різних runs не є ізольованим експериментом лише одного packing-параметра.

Старий E2E wall time — 630,81 с, 27 answer-path calls + 30 judge calls; зовнішня API-плата $0, compute monetary cost не виміряна. [Справжній remote retrieval report](../results/hw2/remote/46469141829/retrieval.json): усі три режими мали macro Recall@5 = 1,0 на 12 development questions; MRR@5 dense_only = 0,8125, hybrid = 0,7667, hybrid_rerank = 0,8472.

Gold labels, human verdicts, thresholds і frozen corpus не змінюються для проходження CI. GitHub failure через низьку якість має лишатися failure. Локальні результати та обмеження: [execution repair](HW2_EXECUTION_REPAIR.md), [packing/completeness](HW2_PACKING_COMPLETENESS.md).

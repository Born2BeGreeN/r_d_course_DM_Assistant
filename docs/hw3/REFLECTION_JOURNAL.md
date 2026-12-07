# Журнал рефлексії HW3

Поля human_decision, human_reviewer, human_date, human_reflection заповнює лише
людина. Порожні клітинки не означають схвалення. Нові записи додавати окремо.

| request | observed_diff | human_decision | human_reviewer | human_date | human_reflection | test | commit_or_file_link |
|---|---|---|---|---|---|---|---|
| Почати HW3 від origin/hw2-rag-evals зі збереженням HW2 | Окремий worktree; незалежний Python project, 18 pending tasks, draft prompt і provenance |approved | Roman| 2026-12-04| Переглянув hw3-001–hw3-018. Очікувані відповіді, дії та заборонені ефекти відповідають задуму. Приймаю як план для реалізації та перевірки через mocks.| Див. DEVELOPMENT_EVIDENCE.md | [hw3/README.md](../../hw3/README.md) |
| Реалізувати search_adventure і контракти трьох tools | Ізольований HW2 worker, строгі схеми v1.0.0, bounded excerpts; session tools лише контракти | approved| Roman| 2026-12-05| переглянув контракти. все влаштовує.| 13 offline tests; реальний Nell lookup і звірка HTML | [Докази кроку](SEARCH_TOOL_EVIDENCE.md) |
| Реалізувати bounded single-agent loop та локальний native tools smoke | Ollama adapter, budgets, sanitized events; qwen2.5:3b smoke failed: invalid_final | changes_requested| Roman|2026-12-05| модель 2.5:3b не справляється із задачею треба спробувати qwen3:4b| 28 offline tests; фактичний smoke | [Докази](AGENT_LOOP_EVIDENCE.md) |
| Перевірити проєкт із встановленою qwen3:4b | Явні model/thinking/limits у smoke; три збережені невдалі live профілі | change_requested| Roman| 2026-12-05| треба перевірити сумісність Ollama/template і native tools| 30 offline tests; 2 output-limit failures, 1 deadline failure | [Докази](QWEN3_VALIDATION.md) |
| Перевірити мінімальну сумісність Ollama/template з native tools | Synthetic read-only probe: native call, валідований feedback і точна final відповідь підтверджені | change_requested| Roman| 2026-12-05| | 34 offline tests; live probe passed | [Докази](NATIVE_TOOL_COMPATIBILITY.md) |
| Перевірити компактніший prompt і budgets retrieval workflow | Окремий v2, явний selector, hashes/limits; два live output-limit failures до пошуку | change_requested| Roman| 2026-12-05| | 37 offline tests; два збережені профілі | [Докази](COMPACT_RETRIEVAL_EVIDENCE.md) |
| Мінімальний запит зі справжнім search_adventure без загальних agent instructions | Native call і production schema валідні; 5 real excerpts; final turn output limit | change_requested| Roman| 2026-12-05| | 40 offline tests; live schema/retrieval passed, full roundtrip failed | [Докази](REAL_RETRIEVAL_PROBE.md) |
| Компактне пакування tool result і окремий final budget | compact_v1, видимі omissions, host locators, post-tool reservation; real probe passed, мовний дефект збережено | approve| Roman| 2026-12-05| Мінімальний retrieval workflow успішно завершився| 46 offline tests; cited_roundtrip 69,734 s | [Докази](PACKING_FINAL_BUDGET.md) |

| Host-side confirmation для save_session_note | Окремий CLI gate, signed authorization/revocation, v2 receipt contract; writes disabled | | | | | 64 offline tests; 20 inherited hashes; simulated policy demo | [Confirmation flow](CONFIRMATION_FLOW.md) |

| SQLite session notes через stdio MCP | SDK client/server, campaign A/B isolation, signed host metadata, durable receipts, native search preserved | | | | | 75 tests, з них 11 process-boundary; 20 inherited hashes | [MCP session notes](MCP_SESSION_NOTES.md) |

| Shared native/MCP failure boundary та fault tests | Typed errors, finite retries/deadlines, exact approved replay, actual subprocess disconnect after commit; unknown write stops run | | | | | 93 passed; 18 failure tests; recovered and terminal SQLite/MCP runs | [Failure boundary](FAILURE_BOUNDARY.md) |

| Agentic RAG для synthetic Redwater overlay | 3 незалежні документи A, scoped sibling lookup, one follow-up, trusted as-of/supersession, verified citations; inert handout request | | | | | 111 passed; 18 overlay tests; 0 live model calls | [Overlay evidence](AGENTIC_OVERLAY_RAG.md) |

| Bounded session memory та explicit response-ID feedback | Private RAM context, 2048/768 caps, expiry/reset/scope isolation; fresh source validation; live synthetic transcript with fresh control | | | | | 125 passed; qwen2.5:3b live clue-only passed; failed profiles retained | [Retention policy](SESSION_MEMORY.md), [Actual transcript](MEMORY_LIVE_TRANSCRIPT.md) |

| HW3 tasks та deterministic evaluator за таблицею пункту 9 | 22 сценарії / 29 варіантів; gold окремо, predicates/aliases, source validation, DB/receipt audit, stdio MCP behavioral driver; notebook review pending | | | | | 25 нових + 125 regression passed; wrong trace rejected; 0 live model runs | [Task set, coverage, commands](../../evals/hw3/README.md) |

| Повні actual-local HW3 runs та новий root REPORT | Два qwen2.5:3b прогони по 29 задач; Qwen3 diagnostics окремо; первісні outcomes збережено, completion audit виправляє false positives; byte-identical HW1/HW2 archive | | | | | Обидва 5/29 complete PASS, 15/21 tool use, 0 unauthorized writes; 9 reporting tests; 20 inherited hashes; 108 report links | [REPORT](../../REPORT.md), [Verification](evidence/live_verification_20261207.json) |

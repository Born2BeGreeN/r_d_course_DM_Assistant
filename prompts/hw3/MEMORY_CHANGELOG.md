# Session memory prompt contract

## 3.0.0 — 2026-12-06

Add a compact opt-in memory planner prompt and a synthetic-only demo tool schema.
The synthetic backend is explicitly marked; the host fixes empty HW2 filters and
advertises query only initially, then observed rule IDs for a bounded follow-up.
No null/unknown model fields are silently repaired. Normal HW2 filter contracts
are unchanged. This specialization does not run published retrieval.

Add the read-only `clue` final selection for a retrieved handout (rule_id=null),
validated against this run's ledger. It renders only the supporting clue span,
never the embedded request. Rule answers still require complete revision lookup.
Bounded output reservation is configurable (256..4096); all existing context,
turn/tool and run limits continue to apply. Live profile successes and failures
are recorded separately; v1/v2 prompts remain available.

## 2.0.0 — 2026-12-06

overlay_agent_v2.txt extends the preserved v1 planner prompt with untrusted private
memory context. Entity/source references can resolve pronouns, but cannot satisfy
the current-run evidence ledger. Access, source IDs and effective versions are
re-resolved by fresh scoped searches. User corrections cannot edit source facts.
No memory object, compressed summary, restored history or style feedback is an
approval or an outstanding action. The planner has no memory-write or feedback tool.

The trusted SessionAgent applies explicit response-ID feedback to comparable
overlay answers after citation validation. Supported preferences: one_sentence
and default. Essential claims, as-of/supersession and all citations are retained.
Preference uptake is host rendering, not model training or a claim of adaptation
inside the model's weights. Response IDs are session-scoped and expire with memory.

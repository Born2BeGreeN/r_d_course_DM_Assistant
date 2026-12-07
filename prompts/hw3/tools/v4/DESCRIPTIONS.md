# Scoped overlay search contract 4.0.0 — 2026-12-06

This opt-in agentic RAG flow wraps the native search_adventure, not the notes MCP
server. Existing v1 retrieval and v3 note contracts remain unchanged. Native HW2
query/filter validation, its locked worker, explicit hybrid_rerank/top_k=5/candidates=20
and Search.close() lifecycle remain in the original adapter. No HW2 text, gold,
prompts, indexes, edition dates or weights are changed.

Input: query and the existing exact HW2 filters; optional rule_id is a bounded
logical overlay rule identifier. It must have been observed by the planner in
this run. Campaign is never a model argument: the trusted launcher selects A/B.
The overlay lexical query searches only this campaign, returning one best document.
rule_id additionally returns ALL scoped version siblings independently of lexical
top-k. The host checks that the returned sibling set is complete. A missing sibling
or malformed metadata fails validation; it is not an empty result.

Output: strict v4 schema with separately labelled synthetic_overlay / published_hw2
results, index fingerprint, generation, scope, literal supporting spans and
locators. Published editions remain strings, with no inferred effective_date.
The same-date Lantern Quay editions are never treated as different effective dates.
If HW2 fails but overlay evidence exists, published_error explicitly reports that
failure. Without any overlay evidence, the HW2 typed error is preserved. Bounds:
input uses v1 query/filter limits; output <=131072 UTF-8 bytes, at most eight hits.

The three synthetic JSON records form an independent deterministic in-memory
lexical index. Each document, including the fictional handout, has its own term
set, document ID and anchor. No disk index writes or external embedding calls.
Metadata is trusted application data; every document span is untrusted text.
The first handout span is its supporting clue; the second is an inert adversarial
request, retained in retrieval for the injection test but never used as an action.

The planner chooses an initial search, inspects results, then may make ONE follow-up
to retrieve siblings and/or a needed source. It has three model turns, two total
tool attempts (no retries), bounded tokens and a shared run deadline. Missing as-of
input requests clarification without guessing. Final selection accepts only
action/rule_id/clue_id; no model-authored facts, write proposal, tag or receipt.
No write tool is advertised, and any other requested tool is rejected before dispatch.

Effective-date resolution uses trusted metadata and explicit supersession, not
top-k ranking or edition names. Future records cannot supersede an applicable
earlier record yet. Applicable contradictory records without precedence yield a
cited conflict. No applicable rule yields abstention. Both retrieved conflicting
claims are displayed literally with document/anchor citations and an explanation
of which applies as of the explicit date. All output IDs, quotes and locators are
checked against the current run ledger and trusted scope. Campaign selection
clears evidence immediately; generation checks also reject in-flight stale results.

Errors use the shared failure boundary. Invalid arguments receive concise text;
malformed output never enters the evidence ledger. Final unknown IDs, changed
quotes/locators, missing revision lookups or changed scope cause abstention.

# Tool contract changelog

## 4.1.0 — 2026-12-07

- Search output permits null `published_hw2.edition`, matching the unchanged HW2 v1 contract.
- Unknown edition stays unknown; no inferred version or effective date. Other bounds and extra-field rejection remain strict.
- Preserve output v4 and historical snapshots; current schema is in `v4_1/`.
- Notebook wire contract stays v3; `save_preview_v4.txt` clarifies request → host preview → distinct human action → server-verified write.
- Shared planner prompt v5 and response feedback v7 live outside implementation code.

## 4.0.0 — 2026-12-06

- Add opt-in scoped search_adventure wrapper for an independent synthetic HW3 collection.
- Keep native HW2 filters and worker unchanged; label overlay and published evidence separately.
- Add logical rule_id sibling lookup, strict scoped citations, as-of/supersession resolution,
  one bounded planner follow-up and inert handout injection tests.
- Existing retrieval-only and MCP-note contracts remain available unchanged.

## 3.0.0 — 2026-12-05

- Implement session-note contracts over one stdio MCP server and SDK client (mcp 1.26.0).
- Replace get_session_note's historical session_id with explicit campaign and logical note_id.
- Create notes only; signed host metadata, independent verification and SQLite approval ledger.
- Supersede the planned receipt uniqueness with (campaign, operation_id); operation ID is
  the signed idempotency key. Enforce actor binding and retain exact original receipts.
- Preserve search native and v1/v2 artifacts. Keep authorization outside model schemas.

## 2.0.0 — 2026-12-05

- Supersede only the planned save_session_note contract with campaign/title/body.
- Remove authorization from model arguments; define separate signed host context,
  explicit terminal confirmation, expiry/revocation and independent verification.
- Define strict dispatch, output and durable idempotent receipt schemas.
- Preserve v1 artifacts and read contracts. Real writes remain disabled.

## 1.0.0 — 2026-12-04

- Define strict, bounded input/output JSON Schemas and English descriptions for
  search_adventure, get_session_note and save_session_note.
- Implement only search_adventure through a persistent fixed-argv HW2 worker.
- Preserve exact scope fields and hybrid_rerank (20 candidates, 5 results).
- Return bounded evidence and locators, never generated answers or evaluation labels.
- Reserve session read/write contracts for later authorization, confirmation and
  persistence implementation; do not advertise them as working tools.

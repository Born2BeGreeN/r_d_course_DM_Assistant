# Agent prompt changelog

## Context view compact_v1 — 2026-12-05

- Add packing_v1.txt: deterministic literal prefixes, at most three ranked hits,
  a 2400-byte UTF-8 payload cap, explicit omissions and truncation flags.
- Preserve complete validated tool results on the host for citation resolution.
- Independent post-tool output/time budgets; no changes to agent_v1/v2 prompts
  or external tool contracts. Normal defaults remain unchanged.

## Retrieval diagnostic 1.0.0 — 2026-12-05

- Add retrieval_probe_v1.json: a constrained public query using the unchanged
  search_adventure schema, real retrieval and a plain Ukrainian final with citation.
- No general agent instructions or final JSON requirement; production defaults unchanged.

## Agent 2.0.0 — 2026-12-05

- Add agent_v2.txt and search_native_v2.txt as an explicitly selected compact profile.
- Combined UTF-8 size reduced from 1989 to 997 bytes. Preserve native tools,
  exact scope, Ukrainian final JSON, citations, abstention, untrusted evidence
  boundaries and disabled writes. Tool input/output schemas are unchanged.
- Agent and capability smoke accept --prompt-version v1|v2; default remains v1.
- Stop events include prompt/tool hashes and limits for reproducible comparisons.

## Diagnostic probe 1.0.0 — 2026-12-05

- Add native_probe_v1.json: one synthetic read-only tool, strict input/output schemas
  and a dynamically generated value to verify native tool-result feedback.
- Separate diagnostic prompt; agent_v1.txt and its behavior are unchanged.

## 1.0.0 — 2026-12-05

- Add agent_v1.txt: native tool decisions, Ukrainian final answer JSON, clarification,
  evidence-aware abstention, optional search reformulation and disabled memory writes.
- Add search_native_v1.txt, the concise native tool description derived from tools/v1.
- Runtime enforces budgets independently of model instructions.

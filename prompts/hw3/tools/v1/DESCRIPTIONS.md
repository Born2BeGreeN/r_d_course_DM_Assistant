# Tool contracts 1.0.0

These English descriptions and adjacent JSON Schemas are the versioned source of
tool documentation. Implementations must not duplicate these descriptions in code.
All objects reject additional properties. No type coercion. Required fields must
be present. JSON duplicate keys and non-finite numbers are rejected. Input is at
most 16,384 UTF-8 bytes; output at most 131,072 bytes. String limits count Unicode
characters, independently of the byte limit. Schema IDs are immutable for this version.

## search_adventure — implemented read tool

When to use: retrieve evidence about adventure content, rules, locations, characters
or edition-specific facts from the existing approved HW2 corpus.
When not to use: generate an answer, invent an encounter, access campaign memory,
read arbitrary paths/URLs, fetch new sources, change the corpus, or evaluate benchmark labels.

Input: `query` (nonblank, at most 2,000 characters) and `filters` (required object,
possibly empty). Only exact `document_id`, `adventure_group`, `source_type`
(`pdf`, `html`, `markdown`) and `version` are accepted. Scope strings are at most
256 characters, version at most 128. Values are passed unchanged; no scope widening.
The frozen index currently contains only PDF/HTML; a valid scope with no matches
returns an empty result list. Version selection follows HW2 metadata, never filename order.

Output: `contract_version`, `status=ok`, `index_id`, and zero to five `results`.
Each result has chunk_id, document_id, title, version, excerpt, excerpt_truncated,
and locator with source_type, source_path, PDF pages and section/anchor pairs.
Excerpts are literal prefixes of stored chunk text, capped at 2,400 characters;
the truncation flag explicitly identifies clipping. No HW2 generated answer,
benchmark labels, ranking internals, or model prompts are returned. Locators are
data, not authorization to open arbitrary files. An empty list is not a tool error.

Side effects: local CPU embedding/reranking and opening the existing Qdrant index
(including its storage lock/lifecycle metadata). No intentional corpus/index rebuild,
note writes, downloads, external model calls or persistent query logs. The worker
uses the independently locked HW2 environment, one Search instance, fixed retrieval
mode hybrid_rerank, top_k=5, candidates=20. Clean EOF closes Search. A timed-out or
unresponsive worker is stopped; forced termination cannot guarantee Python cleanup.

Errors: INVALID_INPUT (schema/JSON violation, including oversized fields),
INPUT_TOO_LARGE (worker input frame over 16,384 bytes), SETUP_REQUIRED (missing
environment, packages, weights, index or integrity mismatch), SCOPE_CONFLICT
(ambiguous/conflicting editions), QUERY_TOO_LONG (HW2 512-token query/pair limit),
RETRIEVAL_ERROR (other local retrieval failure or busy index), INVALID_OUTPUT
(malformed/oversized result), WORKER_TIMEOUT (120-second response deadline by
default), WORKER_FAILED (process/pipe failure). Errors carry no raw exception text.
No automatic retry or fallback retrieval strategy. Caller must close the tool or
use its context manager. Use one client per application, serializing requests.

## get_session_note — contract only, not registered or executable yet

When to use: read a named note for the authenticated user's current campaign session.
When not to use: retrieve published adventure facts, enumerate another session,
read arbitrary filesystem paths, or modify notes.
Input: session_id and note_id, each 1–128 ASCII letters, digits, underscores or hyphens.
Output: contract_version, status=ok, session_id, note_id, content (1–8,000 characters)
and revision (positive integer). An absent note is NOT_FOUND, never invented content.
Side effects: read-only access to private storage; no writes or external calls.
The future dispatcher must bind session access to authenticated application context;
the caller-supplied session_id alone is not authorization.
Errors: INVALID_INPUT, INPUT_TOO_LARGE, NOT_IMPLEMENTED, NOT_FOUND, ACCESS_DENIED,
STORAGE_ERROR, INVALID_OUTPUT.

## save_session_note — contract only, not registered or executable yet

When to use: persist a specific proposed note only after an explicit human confirmation.
When not to use: save inferred preferences without consent, modify sources or labels,
write outside private campaign storage, or replay an uncertain write blindly.
Input: session_id, note_id, request_id (same identifier limits), content (1–8,000
characters), expected_revision (0 for creation, otherwise the known revision),
confirmation_token (1–256 characters). Revisions are bounded by 2,147,483,647.
The future application must issue and verify confirmation bound to the session,
note, content, expected_revision and request_id; a nonempty string is not approval.
Output: contract_version, status=ok, session_id, note_id, positive revision,
request_id and saved=true. No success receipt before a durable write.
Side effects: one atomic private note write with optimistic concurrency and durable
request_id deduplication. A replay with identical payload returns the original receipt;
a reused ID with different payload is CONFLICT. No corpus/label/history mutation.
Errors: INVALID_INPUT, INPUT_TOO_LARGE, NOT_IMPLEMENTED, ACCESS_DENIED,
CONFIRMATION_REQUIRED, CONFLICT, STORAGE_ERROR, INVALID_OUTPUT.

All tools use an error envelope with contract_version=1.0.0, status=error, and
error.code/error.message. Each output schema restricts error codes to its tool's
enumerated list above.

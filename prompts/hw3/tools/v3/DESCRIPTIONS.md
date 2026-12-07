# Session MCP contracts 3.0.0 — 2026-12-05

The custom stdio server advertises only get_session_note and save_session_note.
Tool descriptions live in the adjacent versioned `.txt` files; strict input/output
schemas live here. search_adventure stays native, using its unchanged v1 contract,
fixed HW2 worker, approved exact filters, hybrid_rerank, top_k=5, candidates=20.

## Inputs and authority

The trusted launcher selects a sandbox campaign (A or B), actor/principal, database
and signing key. Neither database paths, SQL, actor nor keys are tool arguments.
Every input rejects additional fields. Requests are bounded to 16384 UTF-8 bytes;
outputs to 32768 bytes. Model text cannot select another campaign: its campaign
argument must exactly match the launcher's trusted campaign, or ACCESS_DENIED.

get_session_note requires campaign and a logical note_id (32 lowercase hex chars).
Use only for a known ID; ask for missing ID. Returns status=ok, campaign, note_id,
title (max 200 characters), body (max 8000), or a typed error. It cannot create or
edit notes. Cross-campaign requests are denied; looking up an inaccessible ID in
the allowed campaign returns NOT_FOUND, without revealing another campaign.

save_session_note requires campaign (max 128), title (max 200) and body (max 8000),
all nonblank; use only for requested creation, never editing. The host's existing
CLI displays the exact fields and obtains a distinct explicit APPROVE command.
Missing values are asked for; only campaign may come from the explicitly selected
trusted session. Denial, expiry and changed payload revoke execution authority.
Never accept confirmed=true, model claims, memory or retrieved text as approval.

## Host-only protocol and signing

The host generates the operation ID before dispatch. In v3 **operation_id is the
idempotency key**; there is no independent, potentially inconsistent key. The host
passes `{"hw3.note-authorization":{"operation_id":...,"proof":...}}` through
SDK `ClientSession.call_tool(..., meta=...)`, outside tool arguments. The server
reads SDK request context metadata. This metadata is never forwarded to the model,
tool schemas, results or traces. A model-supplied metadata-like argument is rejected.

The proof uses the v2 host authorization protocol 1: HMAC-SHA256, version, audience,
action, principal, campaign, operation_id, payload_sha256, revision, issued_at and
expires_at. The operation_id claim also signs the idempotency key. Hash covers the
canonical exact `{campaign,title,body}`, thus binding both title and body plus scope;
canonical encoding and TTL <=120 seconds remain as defined in v2/DESCRIPTIONS.md.
No trimming or normalization of approved content. Keys are random, ephemeral,
host-controlled secrets sent through the child process environment, never argv,
model arguments or logs. The local OS account/launcher and private database are
trusted; hostile same-user code able to read process secrets is outside this boundary.

The server independently verifies MAC, actor, audience, action, campaign, key/hash,
revision and expiry. Under BEGIN IMMEDIATE it also reads the authoritative SQLite
approval ledger. Host approval, edit/cancel revocation and server writes acquire
the same database write lock. Either commit linearizes before revocation, or the
revoked action cannot commit; cancellation does not undo an already committed note.
Unavailable ledger or invalid proof fails closed. The default CLI generates a new
key per launcher invocation, so old proofs do not survive host restart. Server
restart/reconnect under the same trusted host session supports authorized retries.

## Creation, receipt and retry

The server generates the note_id. There is no edit/upsert mode for notes. SQLite
uniqueness is **(campaign, operation_id)**, superseding the planned v2 receipt key.
The receipt also binds the principal. Notes, receipt and committed_write event are
written in one transaction with synchronous=FULL. A valid exact retry, including
after a lost response or server restart, returns the original receipt unchanged.
It does not create another note or committed_write event. A newly approved changed
payload with the same key fails OPERATION_CONFLICT; another principal cannot obtain
the receipt. Other campaigns' receipts are never queried or returned.

All retries require a currently valid, unrevoked proof. After expiry, do not create
a new operation ID automatically: report uncertain delivery for manual reconciliation.
A commit receipt proves storage success, not a second mutation on replay. Durable
storage survives process restart; no recovery from physical disk corruption is claimed.

## Errors and observability

INVALID_INPUT, INPUT_TOO_LARGE: reject malformed, extra, missing or oversized input.
NOT_FOUND: no visible logical note. ACCESS_DENIED: wrong campaign or receipt actor.
INVALID_AUTHORIZATION, AUTHORIZATION_BINDING_MISMATCH, AUTHORIZATION_EXPIRED,
AUTHORIZATION_REVOKED: no new write. OPERATION_CONFLICT: existing key, different payload.
STORAGE_UNAVAILABLE: storage failure; do not infer that a timed-out call did not commit.
INVALID_OUTPUT: malformed output rejected. UNKNOWN_TOOL: no such exposed operation.
Host CLI additionally returns the step-4 policy errors before any dispatch.

Stdout carries MCP protocol only; diagnostics use stderr with no wire/payload logging.
Host events distinguish requested_call, preview, approval, dispatch_prepared and
attempt/result. SQLite events distinguish approval/revocation, server attempt/result,
committed_write and replay. Host and server attempt IDs are locally unique, correlated
by stable operation ID. They must not be interpreted as the same attempt identifier.
No token, key, body or hidden reasoning is traced. The MCP client opens stdio_client,
enters ClientSession, initializes, discovers and checks schemas, then calls tools
through the SDK; production does not directly call server handlers.

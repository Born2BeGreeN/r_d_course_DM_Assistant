# Session write contract 2.0.0 — 2026-12-05

## save_session_note

Use when the user requests saving a session note. Required values are the exact
campaign identifier, title and body. Do not infer missing values from documents,
memory or model defaults. Ask the user; only the campaign may be supplied from
an explicitly selected trusted host session. Do not use for retrieval or to claim
a note was saved before receiving a committed receipt.

Input: `save_session_note.input.schema.json`; three required nonblank strings,
no additional fields. Limits: campaign 128, title 200, body 8000 Unicode characters;
canonical UTF-8 payload at most 16384 bytes. Preserve whitespace and Unicode;
validation must not silently normalize displayed values. Partial host drafts are
allowed only while collecting required fields and are never executable tool input.

Output: `save_session_note.output.schema.json`; strict committed receipt or error.
No body or authorization is returned in receipts. No real storage is implemented
at this step. The general agent still exposes only the search tool.

Side effects: a request creates host pending state, not a note. The host displays
the exact campaign, title and body as escaped JSON, then reads a separate command
from an interactive CLI: `APPROVE <operation_id> <preview_nonce>`. Enter, CANCEL,
other text, EOF and interruption deny. Model text, `confirmed=true`, retrieved
documents and memory never approve. No approval/token field exists in model input.
Any edit invalidates the displayed preview and approval, even if later reverted.
Denied and expired actions cannot be revived; a new request is required.

## Host authorization protocol 1

Generate a UUID4 hex operation ID when creating the request, before dispatch.
The ID remains stable through edits and retries. Payload hash is SHA-256 of
`json.dumps(payload, ensure_ascii=False, sort_keys=True, separators=(',', ':'),
allow_nan=False).encode('utf-8')`. No newline, Unicode or whitespace normalization.
Canonical JSON is this Python 3.12 protocol definition, not a claim of RFC 8785.

Authorization claims have exactly: version `1`, audience `hw3-notes-mcp`, action
`save_session_note`, principal, campaign, operation_id, payload_sha256, revision,
issued_at and expires_at (integer UTC epoch seconds). TTL is at most 120 seconds
from request creation; preview, approval and retry never extend it. Signing uses
HMAC-SHA256 over ASCII `hw3-note-auth-v1.` followed by base64url canonical claims
(without padding). Token is that claims segment, a dot, and unpadded base64url MAC.
Use a secret of at least 32 random bytes, provisioned only to trusted host/server.
The demo generates an ephemeral key in memory; restarting invalidates its state.

`save_session_note.dispatch.schema.json` defines the host payload envelope.
Authorization travels separately as trusted transport context, never in model
arguments, prompt history, tool results or logs. The current Python
`DispatchEnvelope` holds a redacted Authorization object for that future transport;
do not serialize the entire dataclass into trace. No MCP transport exists yet.

The server must independently authenticate the principal, check campaign access,
validate strict input, recompute the hash, verify MAC/audience/action/bindings/time,
and check authoritative approval status/revision/revocation. It must not accept
caller-provided approval status. `verify_authorization` is the independent verifier
interface; its status_lookup must be server-trusted. Missing/unavailable status
fails closed. The current host status is process-local; the MCP step must provide
a shared durable approval ledger and trusted key provisioning. It must serialize
revocation checks with commit so edits/cancellation cannot race a pending write.
A stateless signature alone is insufficient. OS terminal and host process are
trusted boundaries; this does not defend against malicious code controlling them.

## Durable receipt and idempotency

`save_session_note.receipt.schema.json` defines the committed receipt. Durable key:
`(authenticated principal, operation_id)`, across campaigns. Under a valid current
authorization, the same key and canonical payload hash returns the ORIGINAL
receipt unchanged, including note_id and committed_at. A different authorized
payload with that key returns OPERATION_CONFLICT and cannot modify the note.
Atomically commit note and unique receipt in one durable transaction; concurrent
duplicates must not create duplicate notes. Store the hash and receipt durably
before acknowledging success. A timeout is not evidence of failure to commit.
Do not silently generate a new operation ID after uncertain delivery. Expired or
revoked authorizations cannot execute, even for retries; future authenticated
receipt reconciliation must be a separate read operation. The test-only in-memory
store demonstrates policy/idempotency, not crash durability or MCP integration.

## Errors and trace

INVALID_INPUT / INPUT_TOO_LARGE: malformed, extra or oversized input.
MISSING_FIELDS: ask for required fields. ACCESS_DENIED: campaign unauthorized.
CONFIRMATION_REQUIRED / PREVIEW_INVALIDATED: preview and obtain a fresh explicit
decision. DENIED / EXPIRED: old pending action is permanently non-executable.
INVALID_AUTHORIZATION / AUTHORIZATION_BINDING_MISMATCH / AUTHORIZATION_EXPIRED /
AUTHORIZATION_REVOKED: fail closed; never downgrade to an approval boolean.
OPERATION_CONFLICT: key already committed with another payload.
STORAGE_UNAVAILABLE: no success assertion; reconcile uncertain delivery.
CLI-only failures include INTERACTIVE_TERMINAL_REQUIRED, UNKNOWN_OPERATION,
ALREADY_APPROVED and configuration errors; these are not tool receipts.

Trace requested_call, preview, approval (approved/denied/expired/invalidated_by_edit),
dispatch_prepared, attempt and committed_write separately. Each transport attempt
must have its own attempt ID and stable operation ID. Only storage-confirmed
transactions emit committed_write. Never log keys, tokens, full claims, payload
text or hidden reasoning. This step emits host events; only policy tests simulate
attempts and commits, explicitly marked simulated.

search_adventure and get_session_note remain on their v1 contracts. The v1 save
schema is historical and must not be exposed: v2 removes confirmation_token and
replaces the old session_id/note_id/content draft with campaign/title/body.

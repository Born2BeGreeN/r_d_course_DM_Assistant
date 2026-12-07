# Failure boundary prompt contract

## 1.0.0 — 2026-12-05

`failure_boundary_v1.json` contains the model-visible error texts. These are host
messages, not generated facts. Native search and MCP calls share FailureBoundary.
Successful data is returned only after strict tool-output validation. A malformed
response is never evidence. No raw exception, private payload or proof is included
in the error text or trace. Invalid input is recoverable by correcting arguments
against the advertised schema; no automatic retry repeats invalid input.

Categories: invalid_input, access_approval_denied, no_evidence,
revision_idempotency_conflict, timeout, transient_transport_failure,
permanent_failure. Only a validated empty search or NOT_FOUND is no_evidence.
Worker/process failures are transport/permanent failures, never empty evidence.

Only timeout and known transient transport conditions (connection closed, 429,
503) allow automatic retries. Unknown exceptions, malformed output, denial and
conflicts do not. Finite attempts and exponential backoff consume the same run
deadline and global attempt allowance. Each call's deadline includes its retries,
backoff, process startup and SDK discovery; it is not reset per attempt.

For writes, the immutable signed envelope and original operation/idempotency key
are retained across reconnect/replay. Receipt operation, campaign, actor and payload
binding are checked. An ambiguous write is unknown until a valid original receipt
is received. Later denial/expiry does not prove that an earlier attempt failed to
commit. Unverifiable writes latch run stop and display the Ukrainian unknown-write
message to the DM. Never synthesize success or create a replacement operation.

FAULTS is opt-in, disabled by default. Host fault plans inject timeout, 429, 503,
renamed_field or missing_field, after input validation. A disconnect_after_commit
plan is passed only through trusted launcher configuration and exits the actual
MCP process after SQLite commit and before reply. Fault configuration is never a
model-visible tool argument. Normal tool schemas and versioned v1/v3 outputs are
unchanged. Test scenarios use dependency-injected clock, sleep and call functions;
production uses monotonic time and asyncio deadlines.

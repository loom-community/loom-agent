# P2 governance-kernel injection

The imported runtime now creates `nanomuse.governance.GovernanceBridge` beside the runtime
Sentinel. The bridge owns a `PersonalApp` from `src/loom_agent`, so plans, approvals, journal,
dual budget and STOP state use the same data directory as the runtime.

## Enforcement path

`Sentinel._guard_assessed()` maps each assessed call to a kernel effect. Reads remain readable;
memory updates and file writes are `write`, forget is `irreversible`, and egress is `external`.
After the existing Sentinel decision, the bridge creates an exact plan for the tool arguments,
binds approval to the plan hash and parameter hash, checks the kill switch, reserves the daily
budget, journals authorization, and consumes the call approval once. A changed payload therefore
cannot reuse the approval, and a repeated payload is rejected after consumption.

Memory tools still use the runtime SQLite store for compatibility, but their writes now cross the
same governance gate. The kernel ledger remains the durable provenance/quarantine projection and
the Markdown profile remains a projection, not the authority.

## Tests

```text
PYTHONPATH=src:clients/loom-agent .venv/bin/pytest -q clients/loom-agent/tests/test_p2_injection.py
5 passed
.venv/bin/pytest -q
106 passed
```

The P2 tests cover unapproved write/external denial, exact parameter hash binding, approval
consumption on repeat, dual-budget and STOP enforcement, external-memory quarantine, and journal
evidence. No real model endpoint is configured; these tests use deterministic kernel objects and
do not request credentials.

The imported Sentinel regression suite was not run to completion in this minimal kernel venv
because the optional client dependency set is incomplete (`cryptography` is missing after
`httpx` installation). The existing 106 kernel tests remain green.

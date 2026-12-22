# Governance kernel portability

This document defines the boundary for moving loom-agent governance ideas into the nanoMuse runtime or a separate service. It is a design guide, not a license to copy GPL-3.0 implementation into a closed backend.

## Kernel interfaces

- Effect classification: `read`, `propose`, `write`, `external`, `irreversible`.
- Plan approval: canonical plan payload, SHA-256 plan hash, parameter-bound approval, expiry, re-review and fail-closed status checks.
- Dual budget: money and attention counters, atomic reservation, explicit suppression on overage.
- Memory ledger: provenance, source classification, quarantine for external material, supersedes, and bounded projections.
- Journal: append-only hash chain, redacted payloads, replay verification, and audit event kinds.

A portable adapter should expose these contracts without copying the GPL-3.0 Python files into a closed backend. The design ideas and protocol shapes can be reimplemented independently after legal review; retain attribution and comply with the repository's GPL-3.0-only license when distributing this code.

## Single-user assumptions and service replacements

The local implementation assumes one user, SQLite, a hash-chained JSONL journal, a local data directory, POSIX file locks, and a local STOP marker. A multi-tenant service must replace these with tenant-scoped transaction storage, a database uniqueness/serialization primitive, KMS-backed redaction/secrets, durable audit streams, tenant-scoped capability grants, and an authenticated kill-switch control plane. Never use one process-global budget, journal, or STOP marker across tenants.

## Minimum migration checklist

1. Preserve canonical plan hashing and compare the server-computed hash to every client action.
2. Make approval expiry and status checks server-side, including re-review invalidation.
3. Atomically reserve money/reach/approval budgets per tenant and record rejection events.
4. Store only provenance and hashes for route-only relay frames, never raw message/file content.
5. Keep external material quarantined until an explicit user-confirmed promotion path.
6. Provide replayable audit records with tamper verification and retention policy.
7. Add contract tests for unauthorized fetch, hash mismatch, expired approval, over-budget suppression, and kill-switch denial.

Python support is 3.12+ for both the local kernel and this repository's development commands.

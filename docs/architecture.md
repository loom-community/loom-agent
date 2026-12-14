# loom-agent architecture

## Runtime layers

1. **Sources** — `local_files`, `ics`, and `web_search` are read-only adapters. Each material
   item carries source, locator, timestamp, summary, and an external flag.
2. **Workflow** — `daily_digest_spec()` declares `collect → script_gate → model → limit →
   deliver`. The deterministic gate suppresses empty, quiet, or already-generated runs
   before model invocation. The limit stage enforces the configured maximum of three items.
3. **Policy and execution** — M3 plans bind ordered effect-labelled steps to a SHA-256 hash.
   Approval, capability ceiling, Rule of Two, daily budgets, and kill switch are checked
   before a side effect. A plan mutation pauses execution and requires a new approval.
4. **Persistence** — the hash-chained JSONL journal records decisions and outcomes; SQLite
   stores queryable claims; `profile.md` is a bounded projection of active claims.

## Writer and recovery model

All journal appends take the journal lock. The lock is re-entrant in a process and uses an
OS file lock across processes. Journal verification recomputes sequence, previous-hash, and
record-hash links. Claim deletion replaces the original claim event with a content-free
erasure marker and rechains subsequent records; a rebuild cannot recover the deleted text.

The scheduler remains foreground-only. It polls configured time and local-file signatures;
signatures include SHA-256 content hashes so same-size rewrites on coarse-mtime filesystems
are visible. `Ctrl-C` exits cleanly and no system daemon is installed.

## M5 packaging boundary

The Python package is the governance-kernel implementation, not the product UI. The product
shape is a Flutter client connected to the governance daemon and approved connectors. npm,
PyInstaller, CI matrix, and SHA-256 binary manifest work are distribution preparation assets;
they do not replace the Flutter client or daemon architecture.

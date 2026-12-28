# Changelog

## Unreleased — M5 documentation and release preparation

- Closed the memory review P1 gaps: a journaled `confirm` promotes a quarantined claim (CLI
  `memory confirm`, approval-bound, and `GovernanceBridge.memory_confirm` for a runtime id),
  the profile compacts archived claims inside its budget instead of failing, claims accept an
  `expires_at` that removes them from the listing and the profile, a governed forget erases the
  runtime copy and its vectors instead of leaving a restorable log entry, `clear()` is logged,
  and a memory write after private data was read asks for approval in every mode. Added
  `tests/test_memory_p1.py` and `clients/loom-agent/tests/test_memory_p1.py`.
- Fixed the four confirmed memory P0 findings: each projected runtime memory keeps its own
  ledger subject instead of sharing `runtime:memory`, `Memory.add` is blocked by the `STOP`
  marker, an unverified inferred projection is recorded at confidence 0.6 and quarantined, and
  an `irreversible` call is no longer exempted by auto mode or a standing grant. Added a
  regression test for each (`159 passed` kernel suite; memory, projection and Sentinel tests
  in `clients/loom-agent` pass).
- Re-locked `uv.lock` to the published `loom-runtime==0.0.12` (constraint unchanged at
  `>=0.0.10,<0.1`); re-ran the full suite (`154 passed, 3 skipped`; `158 passed` with
  `clients/loom-agent[dev]` installed), ruff, quickstart, and a real-model digest smoke with
  usage accounting evidence.
- Raised the runtime floor to the published `loom-runtime>=0.0.10,<0.1`, re-locked `uv.lock` to
  0.0.10, and aligned the release-draft workflow and `scripts/build-binary.py` with that pin.
- Built the preset on `loom.harness.simple_agent`, which 0.0.10 recommends over the deprecated
  core factory.
- Implemented the previously empty M5 modules: `loom_agent.export.bundle` / `bundle_json` for a
  redacted read-only state snapshot, and `loom_agent.trust_report.report` for journal chain,
  status, budget headroom, and denial evidence.
- Made the kernel suite hermetic: an autouse `tests/conftest.py` fixture drops ambient
  `LOOM_MODEL*`/`OPENAI_API_KEY` variables so digest tests never call a real endpoint, and the
  WebUI re-review tests skip instead of failing collection when `nanomuse` is not installed.
- Corrected the mobile approval design doc to match the server routes that exist, and refreshed
  the release checklist with the CLI chain evidence.
- Added architecture, security-model, experiment placeholder, and release checklist docs.
- Documented the published-runtime dependency transition and packaging work; packaging remains preparation-only.
- Product positioning now names a Flutter client, governance daemon, and connectors; the
  Python package is the governance-kernel component rather than the product UI.
- Switched project licensing metadata and `LICENSE` to GPL-3.0-only; added third-party notice
  tracking with a reserved nanoMuse entry.
- Added the selective nanoMuse client base under `clients/loom-agent/`, recorded its source
  commit and preserved upstream notices. Web and desktop branding now identifies loom-agent;
  the Android build remains blocked by the imported `:rclone:` dependency.

## 0.1.0 — M3 baseline (proposed)

- Added plan-bound approvals, effect classification, capability grants, Rule of Two checks,
  dual daily budgets, and a file-backed kill switch.
- Added CLI approval inbox, budget bill, stop/resume controls, and offline Studio receipts.

## M2

- Added local-files, ICS, and web-search read-only sources, daily digest WorkflowSpec, and
  foreground scheduler with time/file triggers.
- Added provenance citations, ICS RRULE basic-subset diagnostics, hard digest item limits,
  and durable journal accounting.

## M1

- Added the SQLite memory claim ledger, provenance/conflict handling, bounded profile
  projection, hash-chained journal, redaction, and deletion closure.

# Release preparation checklist

This is a preparation checklist. Do not publish or tag without explicit user confirmation.

## Required gates

- [x] `pytest -q` is green on a clean checkout: `106 passed` on committed HEAD.
- [x] `ruff check .` is clean.
- [x] `examples/quickstart.py` exits 0.
- [ ] CLI `init → digest → plan → approve → execute → budget → journal verify` is evidenced.
- [x] Framework sibling `../loom` is clean.
- [x] Secret scan found no credential-shaped matches in tracked source/docs/scripts; test fixtures retain deliberate redaction placeholders.
- [x] Real-model gap is reported as unverified because no endpoint was configured.

## Package and distribution gates

- [x] Switched from the editable sibling dependency to `loom-runtime>=0.0.5`; a fresh
  venv installed the PyPI `loom-runtime==0.0.5`, ran 106 tests, ruff, and quickstart.
- [x] Built and smoke-tested the native `darwin-arm64` PyInstaller binary: 25,444,176 bytes,
  SHA-256 `062f976ee8d17187b8e9f5490e0535e8ebef61471a4330aa5329c3ac473fe14d`; `--help`,
  `init`, all-sources-off `digest`, and `journal verify` exited 0. Linux x64 remains a CI-runner task.
- [x] Generated and verified the SHA-256 manifest for the darwin binary; tamper/missing-file
  failure checks were validated in the preparation run.
- [x] Checked npm scope `@loom-community` without registering or publishing: exact package and scope listing returned HTTP 404 / zero packages on 2026-12-14; this is unavailable or not registered under the current npm identity.
- [x] Reviewed npm optional platform package placeholders, postinstall linking, and CI matrix.
- [x] `loom-agent update` is user-triggered notification-only: it prints a digest/release
  prompt, writes `update_requested` to the journal, and never silently self-updates.

## Metadata and legal gates

- [x] Keep GPL-3.0-only `LICENSE` and confirm package metadata describes the governance kernel.
- [x] Suggested first release version: `0.1.0`; tagging still requires user confirmation.
- [x] Add M1–M3 entries to `CHANGELOG.md`.
- [x] Review repository description/topics and release notes; repository metadata changes remain a release-owner action.
- [x] Confirm nanoMuse boundary and no copied GPL/non-compatible code, prose, or assets.
- [x] Confirm M4 remains “not started” unless separately authorized.

## Explicitly not done in this task

No npm/PyPI publication, no release tag, no binary release, and
no M4 experiment were performed.

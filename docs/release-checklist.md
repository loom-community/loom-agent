# Release preparation checklist

This is a preparation checklist. Do not publish or tag without explicit user confirmation.

## Required gates

- [ ] `pytest -q` is green on a clean checkout.
- [ ] `ruff check .` is clean.
- [ ] `examples/quickstart.py` exits 0.
- [ ] CLI `init → digest → plan → approve → execute → budget → journal verify` is evidenced.
- [ ] Framework sibling `../loom` is clean.
- [ ] Secret scan covers source, tests, docs, build output, and generated files.
- [ ] Real-model gap is either closed with an approved env endpoint or reported as unverified.

## Package and distribution gates

- [x] Switched from the editable sibling dependency to `loom-runtime>=0.0.5`; a fresh
  venv installed the PyPI `loom-runtime==0.0.5`, ran 106 tests, ruff, and quickstart.
- [ ] Build and smoke-test a PyInstaller binary for at least `darwin-arm64` and `linux-x64`.
- [ ] Generate and review the SHA-256 manifest.
- [x] Checked npm scope `@loom-community` without registering or publishing: exact package and scope listing returned HTTP 404 / zero packages on 2026-12-14; this is unavailable or not registered under the current npm identity.
- [ ] Review npm optional platform package placeholders, postinstall linking, and CI matrix.
- [ ] Define `loom-agent update` as user-triggered only: digest notification plus a journal
  record; never silently self-update.

## Metadata and legal gates

- [ ] Keep Apache-2.0 `LICENSE` and confirm package metadata describes the personal agent.
- [ ] Suggested first release version: `0.1.0`; obtain confirmation before tagging.
- [ ] Add M1–M3 entries to `CHANGELOG.md`.
- [ ] Review repository description/topics and release notes.
- [ ] Confirm nanoMuse boundary and no copied GPL/non-compatible code, prose, or assets.
- [ ] Confirm M4 remains “not started” unless separately authorized.

## Explicitly not done in this task

No npm/PyPI publication, no release tag, no binary release, and
no M4 experiment were performed.

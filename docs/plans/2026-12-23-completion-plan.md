# loom-agent completion plan — 2026-12-23

Scope: debugging and completing the Python governance kernel in this repository. The imported
client base under `clients/loom-agent/` stays frozen, and the sibling `../loom` runtime
repository is never modified. No commit, push, PR, or merge is part of this task.

## Verification baseline (measured on this machine)

Commands run from the repository root, with `uv sync --group dev` producing `.venv`
(Python 3.13.13, `loom-runtime==0.0.9` from `uv.lock`):

```sh
.venv/bin/pytest -q          # 2 collection errors -> exit 2
.venv/bin/ruff check .       # All checks passed
.venv/bin/python examples/quickstart.py   # exit 0
.venv/bin/loom-agent init/digest/plan/approvals/plan execute/budget/journal verify/status/studio
                             # full CLI chain exit 0, journal verify OK
```

Observed failures, in order of severity:

1. `pytest -q` aborts during collection: `tests/test_webui_rereview_behavior.py:4` and
   `tests/test_webui_rereview_timeout.py:4` import `nanomuse` unconditionally, so a checkout
   without the client runtime installed cannot run the suite at all. The sibling
   `tests/test_webui_approval_behavior.py:5` already uses `pytest.importorskip("nanomuse")`.
2. With ambient model credentials in the environment (`LOOM_MODEL_BASE_URL`,
   `LOOM_MODEL_API_KEY`, `LOOM_MODEL` are set on this machine), `tests/test_digest_connectors.py`
   fails twice with `openai.AuthenticationError: 401 Invalid API key`. Both tests pass
   `model=None`, so `workflows._default_model()` selects the real endpoint from the environment
   instead of the deterministic `ScriptedModel`. `tests/test_m2.py:19` already guards this with
   an autouse `monkeypatch.delenv("LOOM_MODEL_BASE_URL")` fixture; the connector tests have no
   such guard and there is no `tests/conftest.py`.
3. Runtime version drift: `pyproject.toml` declares `loom-runtime>=0.0.9` and `uv.lock` pins
   `0.0.9`, while PyPI publishes `0.0.10` (released 2026-12-22). `README.md:70` still claims
   the package "declares the published PyPI runtime `loom-runtime>=0.0.5`" and that "`uv.lock`
   pins the published 0.0.5 artifact", which contradicts `README.md:84`, `pyproject.toml`, and
   `uv.lock`. `.github/workflows/release-draft.yml:39` and `scripts/build-binary.py:13` still
   install `loom-runtime>=0.0.5,<0.1`.
4. Deprecation under `loom-runtime` 0.0.10: `src/loom_agent/preset.py:3` imports
   `from loom import simple_agent`. Verified with 0.0.10 installed, this emits
   `loom.simple_agent is the core factory without middleware/extensions; use
   loom.harness.simple_agent for presets`. `loom.harness.simple_agent` exists in both 0.0.9 and
   0.0.10 and accepts the same keyword arguments `preset.personal_agent` forwards
   (`model`, `tools`, `budget`, `policy`).
5. Unimplemented M5 modules: `src/loom_agent/export.py` and `src/loom_agent/trust_report.py`
   each contain a single docstring line and no code. `README.md:195` promises "Export,
   shutdown/removal, and trust reports are planned for M5".
6. Stale mobile approval doc: `docs/mobile-approval-design.md:29` states that the re-review HTTP
   route and the id-scoped card fetch "are not yet exposed by the imported server". They are:
   `clients/loom-agent/nanomuse/server/api.py:735` (`GET /api/approvals/{approval_id}`) and
   `clients/loom-agent/nanomuse/server/api.py:748`
   (`POST /api/approvals/{approval_id}/re-review`), covered by
   `tests/test_mobile_approval_server_contract.py:12`.
7. Stale release gate: `docs/release-checklist.md:10` leaves the CLI chain
   `init → digest → plan → approve → execute → budget → journal verify` unchecked even though
   this run executed it successfully, and `docs/release-checklist.md:7` plus `README.md:23`
   quote a `106 passed` count that predates the P4/P6 test additions (current suite:
   146 passed, 1 skipped, plus the two optional client-runtime modules).

## Items 1–7: goals, steps, acceptance, risk

### 1. Make `pytest -q` collectible without the client runtime

- Goal: the kernel suite runs green on a plain `uv sync --group dev` checkout, and the optional
  WebUI behaviour tests still execute in CI where `clients/loom-agent[dev]` is installed.
- Steps: replace the unconditional `nanomuse` imports in the two re-review test modules with
  `pytest.importorskip("nanomuse")`, matching `tests/test_webui_approval_behavior.py`.
- Acceptance: `.venv/bin/pytest -q` exits 0 with `1 skipped` style reporting and no collection
  errors; with `nanomuse` installed the same modules still run.
- Risk: low. Skip-instead-of-error could hide a real regression locally, but CI installs the
  client runtime, which is the existing and accepted tradeoff for
  `tests/test_webui_approval_behavior.py`.

### 2. Keep digest tests hermetic against ambient model credentials

- Goal: `tests/test_digest_connectors.py` exercises the deterministic default model regardless of
  the operator's environment, so a configured real endpoint cannot turn kernel tests into
  network calls.
- Steps: add `tests/conftest.py` with an autouse fixture that deletes `LOOM_MODEL_BASE_URL`,
  `LOOM_MODEL_API_KEY`, `LOOM_MODEL`, and `OPENAI_API_KEY` for every test. No test currently
  sets those variables (`rg "setenv\(.LOOM_MODEL" tests` is empty), and the tests that need the
  offline default already delete `LOOM_MODEL_BASE_URL` themselves, so nothing loses coverage.
- Acceptance: with `LOOM_MODEL_*` and `LOOM_MODEL_API_KEY` exported in the shell,
  `.venv/bin/pytest -q` passes with no `openai` network call; product behaviour of
  `workflows._default_model()` is unchanged.
- Risk: low, but a future test that wants to assert real-endpoint selection must set the
  variables itself with `monkeypatch.setenv`.

### 3. Align the declared runtime version with the published artifact

- Goal: `pyproject.toml`, `uv.lock`, docs, and packaging scripts describe one runtime floor.
- Steps: raise the dependency to `loom-runtime>=0.0.10,<0.1`, re-lock with
  `uv lock --upgrade-package loom-runtime`, update `.github/workflows/release-draft.yml` and
  `scripts/build-binary.py` to the same constraint, and correct `README.md:70` plus
  `docs/release-checklist.md:17` so the prose matches the pin actually used.
- Acceptance: `uv sync --group dev` installs 0.0.10; `uv.lock` records
  `loom-runtime==0.0.10`; the full suite and `ruff check .` pass on that runtime;
  `rg "0\.0\.[59]" pyproject.toml uv.lock README.md .github scripts` shows no stale floor.
- Risk: medium. 0.0.10 changes streaming/adapter behaviour in the runtime, so the suite is the
  gate; measured locally it is 146 passed / 1 skipped on 0.0.10.

### 4. Stop using the deprecated core preset factory

- Goal: `personal_agent()` builds the harness preset on both 0.0.9 and 0.0.10 without a
  deprecation warning.
- Steps: import `simple_agent` from `loom.harness` in `src/loom_agent/preset.py`, and add a test
  asserting no `DeprecationWarning` is raised and that a `policy` is forwarded.
- Acceptance: `python -W error::DeprecationWarning -c "from loom_agent.preset import
  personal_agent; ..."` exits 0 on the installed runtime; new test passes.
- Risk: low. `loom.harness.simple_agent` is public in both versions; the forwarded keyword set is
  unchanged.

### 5. Implement the empty M5 export and trust-report modules

- Goal: give `src/loom_agent/export.py` and `src/loom_agent/trust_report.py` real, journal-backed
  behaviour so the M5 promise in `README.md:195` is met for export and trust reports.
- Steps: `export.bundle(app)` returns a redacted, deterministic snapshot of the memory claims
  (active and quarantined), approval receipts with plan hashes and statuses, the day's budget
  snapshot with limits, and the kill-switch state, reusing `journal.redact()` and
  `journal.canonical()`. `trust_report.report(app)` returns governance evidence: journal chain
  validity, claim counts by status, approval counts by status, budget usage versus limits,
  kill-switch state, and counts of the denial events already journaled
  (`budget_exceeded`, `approval_expired_denied`, `kill_switch` blocked, `digest_failure`). Both
  are read-only: they never append to the journal, mutate claims, or touch the STOP marker.
- Acceptance: new `tests/test_export_m5.py` and `tests/test_trust_report_m5.py` cover the shapes,
  redaction of a secret-looking claim value, an invalid journal being reported as unverified,
  and that neither function appends journal records. `ruff check .` and the full suite stay
  green, and `README.md` states export and trust reports are implemented while shutdown/removal
  remains planned.
- Risk: medium in scope terms only — these are new public functions, so they are additive and
  cannot change existing gates. No CLI subcommand is added in this pass; wiring
  `loom-agent export` / `loom-agent trust-report` stays an explicit follow-up so this change
  remains minimal.

### 6. Correct the mobile approval implementation boundary

- Goal: `docs/mobile-approval-design.md` describes the server surface that exists in the imported
  client tree today.
- Steps: replace the "not yet exposed" paragraph with the two existing routes, the hash/expiry
  recheck behaviour recorded at `clients/loom-agent/nanomuse/server/api.py:764`, and the contract
  test that pins them.
- Acceptance: no doc statement contradicts `tests/test_mobile_approval_server_contract.py`.
- Risk: none (documentation only). The imported client code is not touched.

### 7. Refresh the release checklist and test-count evidence

- Goal: the checklist and README quote the state this run actually verified.
- Steps: check the CLI chain gate with the command sequence and observed outputs, replace the
  stale `106 passed` figures with the measured suite totals, and record the runtime floor used.
- Acceptance: every checked box is reproducible from the commands in this document.
- Risk: none (documentation only). No publish, tag, or binary build is performed.

## Explicitly not done in this pass, with reasons

- IMAP read-only metadata fetch: `README.md:44` documents the message-id-only summary and empty
  timestamp as intentional until metadata fetch exists. Implementing it means reading mail
  headers from a live mailbox, which cannot be verified here (only fake IMAP clients exist in
  `tests/test_imap_connector.py`), so it stays a documented gap rather than an unverifiable
  change.
- M4 14-day experiment: `docs/experiment.md:3` records a user decision not to start it. No
  simulated results are written.
- Real-phone approval validation: `docs/p6-mobile-true-service-evidence.md:16` needs the operator
  to open the LAN address on a device.
- Android build, Linux binary, npm/PyPI publication, release tagging: blocked on the imported
  `:rclone:` dependency (`docs/p1-build-report.md`) and require explicit user confirmation
  (`docs/release-checklist.md`).
- `GET /api/approvals/{id}` / re-review work inside the imported server: those routes already
  exist, and the client tree is frozen by the selective maintenance policy.

## Runtime interface notes (no sibling-repo change requested)

Nothing in this plan is blocked on `loom-runtime`. The kernel only needs the surface that 0.0.9
and 0.0.10 both publish: `loom.core.types.Action`, `loom.core.policy.Policy`,
`loom.core.tools.Tool`, `loom.core.model.ModelRequest`, `loom.models.ScriptedModel`,
`loom.models.OpenAICompatibleModel`, `loom.workflow.{EdgeSpec,NodeBase,Registry,Runner,StateField,
WorkflowSpec}`, and `loom.harness.simple_agent`. The only 0.0.10 signal is the deprecation of the
core `loom.simple_agent` factory in favour of `loom.harness.simple_agent`, which item 4 adopts.

## Results after implementation

All seven items landed in the working tree; no commit, push, PR, or merge was performed.

```sh
uv sync --group dev                      # installs loom-runtime==0.0.10 per uv.lock
.venv/bin/pytest -q                      # 154 passed, 3 skipped (was: 2 collection errors)
.venv/bin/ruff check .                   # All checks passed
.venv/bin/python examples/quickstart.py  # exit 0
```

- Hermeticity re-verified with a deliberately invalid endpoint exported
  (`LOOM_MODEL_BASE_URL=https://api.openai.com/v1 LOOM_MODEL_API_KEY=sk-invalid LOOM_MODEL=gpt-x`):
  still `154 passed, 3 skipped`, and no `openai` request is attempted. Before the
  `tests/conftest.py` fixture the same environment produced two
  `openai.AuthenticationError: 401` failures in `tests/test_digest_connectors.py`.
- The 3 skips are `tests/test_webui_approval_behavior.py`,
  `tests/test_webui_rereview_behavior.py`, and `tests/test_webui_rereview_timeout.py`, which need
  the imported client runtime. CI installs `clients/loom-agent[dev]`
  (`.github/workflows/ci.yml:12`), so those tests still execute there.
- On `loom-runtime==0.0.10` the suite is 154 passed / 3 skipped, so the version raise introduced
  no regression; `python -W error::DeprecationWarning` on `personal_agent()` is now clean.
- M5 modules verified end to end against a real data directory: `bundle()` reported the active
  claim and the completed approval receipt, `report()` reported `journal.valid=True`,
  `budget.used={'money': 1.25, 'reach': 0, 'approvals': 1, 'digest_items': 0}` with matching
  headroom and empty denials, and repeated calls appended no journal records.
- Remaining out-of-scope gaps are unchanged and listed above: IMAP metadata fetch, M4 experiment,
  real-phone validation, Android/Linux binaries, and publication.
- CI-configuration run also verified: with `clients/loom-agent[dev]` installed
  (`uv pip install -e "clients/loom-agent[dev]" loom-runtime==0.0.10 pytest-asyncio`), the same
  suite reports `158 passed` with no skips, so the three WebUI behaviour modules execute rather
  than silently skip once the client runtime is present.

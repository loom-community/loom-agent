# loom-agent

[English](README.md) | [简体中文](README.zh-CN.md)

**A multi-endpoint personal agent with a LOOM (Loop Orchestration & Operations Management)
governance kernel.**

This repository contains the Python governance kernel: an auditable memory ledger, local daily
digest, plan-bound approvals, effect gates, capability grants, dual daily budgets, and a
file-backed kill switch. The selective nanoMuse multi-endpoint client base under `clients/` and
the connector surfaces are separate product layers — this Python package is the governance
kernel, not the product UI.

License: GPL-3.0-only. See [LICENSE](LICENSE) and [THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md)
for the source-tracking policy for imported and future copied components.

## Status

`loom-agent` is in development. Nothing is published to npm or PyPI and no release tag is
claimed. The package version is `0.1.0`; it depends on the published runtime
`loom-runtime>=0.0.10,<0.1`, and `uv.lock` pins the published `0.0.12` artifact.

What is enforced and evidenced today:

- **P2 runtime boundary** — source classification and quarantine of external material, tool
  pricing taken from the registered tool class (never model arguments), `supersedes` mapping
  runtime memory ids to kernel claim ids, kernel ledger written before the runtime projection,
  standing grants persisting tool/scope/target/conversation/parameter hash, and journal
  verification/replay that detects tampering and restores claim state.
- **P4 route-only relay** — `loom_agent.connectors.relay.RouteOnlyRelay` is a separate opt-in
  layer that persists only pairing/revocation state and payload metadata hashes. The imported
  base still has content-bearing stores; the audit is in
  [docs/p4-relay-report.md](docs/p4-relay-report.md).
- **P6 preparation** — approval cards bind plan hash, effect, expiry, budget snapshot, and
  visible kill-switch state; the proactive meter journals useful/intrusive feedback, reach
  events, and suppressions under the same daily limits. This is preparation only: the 14-day
  experiment has not started and no real tenant is used. The card contract and data flow are in
  [docs/mobile-approval-design.md](docs/mobile-approval-design.md).

Evidence: `67` P2/Sentinel tests and `106` kernel regression tests are described in
[docs/p2-injection-report.md](docs/p2-injection-report.md) with a reproducible journal-replay
command. The suite has since grown: `.venv/bin/pytest -q` reports `154 passed, 3 skipped` on
`loom-runtime==0.0.12`; the skips are optional WebUI behaviour tests that need the imported
client runtime.

A one-off real-model digest smoke ran on 2026-12-25 against `loom-runtime==0.0.12` with the
endpoint and key injected only through environment variables; usage accounting is recorded in
[docs/real-model-digest-evidence.md](docs/real-model-digest-evidence.md). `ScriptedModel` remains
the default offline path. Never place a key in config, journal, docs, or the repository.

## Install and develop

Requires Python 3.12+ and [`uv`](https://docs.astral.sh/uv/).

```sh
uv sync
.venv/bin/pytest -q
.venv/bin/ruff check .
.venv/bin/python examples/quickstart.py
```

The sibling `../loom` checkout is useful for framework development but is not a runtime
dependency of this package.

## Quick start

```sh
LOOM_AGENT_DATA_DIR=/tmp/my-agent .venv/bin/loom-agent init
LOOM_AGENT_DATA_DIR=/tmp/my-agent .venv/bin/loom-agent digest
LOOM_AGENT_DATA_DIR=/tmp/my-agent .venv/bin/loom-agent journal verify
LOOM_AGENT_DATA_DIR=/tmp/my-agent .venv/bin/loom-agent run
```

`init` defaults to `~/.loom/agent/`, disables all three sources (`local_files`, `ics`,
`web_search`), and configures a digest at 08:30 with at most three entries. Edit `config.toml`
to enable sources:

- `local_files` — explicit text/Markdown paths under the data directory.
- `ics` — local calendar paths under that directory; reads future events.
- `web_search` — requires a query and network access through LOOM's existing `ddgs` dependency.

Sources are read-only; external material never becomes long-term memory automatically.

`digest` prints JSON, journals outcomes, and — when material is available and the script gate
allows it — writes `digests/YYYY-MM-DD.json`. The gate suppresses empty, quiet, or
already-generated days without calling the model, and the journal records suppression and source
diagnostics. A real endpoint is rejected when its cost is not bounded by the configured daily
budget. Untrusted text is quarantined and cannot authorize a write or external action.

`run` polls the configured daily time and local-file mtimes in the foreground; Ctrl-C stops it.
A single-writer file lock keeps only one `run` holder per data directory. Local-file polling
compares SHA-256 content hashes alongside metadata, so same-size rewrites on coarse-mtime
filesystems still trigger an event. Triggered runs still honor the daily gate. No background
service is installed.

The default model is a keyless `ScriptedModel` for an offline end-to-end demonstration, **not** a
real-model evaluation. For a real OpenAI-compatible endpoint, provide `LOOM_MODEL_BASE_URL`,
`LOOM_MODEL_API_KEY` (or `OPENAI_API_KEY`), and `LOOM_MODEL` through the environment.

### ICS subset

ICS parsing covers a declared basic subset: `VEVENT` blocks with `DTSTART`/`DTEND`/`SUMMARY`
(UTC, `TZID` via the system tz database, and all-day `VALUE=DATE`), plus `RRULE`
`FREQ=DAILY|WEEKLY` with `INTERVAL`/`COUNT`/`UNTIL` expanded inside the future window. Anything
outside that subset (other `FREQ` values, `BY*` parts, malformed dates, unknown time zones,
missing `DTSTART`) fails closed: the digest reports the source as skipped with an explicit
diagnostic in the result and journal instead of silently dropping events.

## Plans, approvals, budgets, and stop

Create and inspect a plan, then approve its exact hash before execution.

```sh
LOOM_AGENT_DATA_DIR=/tmp/my-agent .venv/bin/loom-agent plan propose "Review milestones" --cost 1.25
LOOM_AGENT_DATA_DIR=/tmp/my-agent .venv/bin/loom-agent approvals list
LOOM_AGENT_DATA_DIR=/tmp/my-agent .venv/bin/loom-agent approvals approve APPROVAL_ID PLAN_HASH
LOOM_AGENT_DATA_DIR=/tmp/my-agent .venv/bin/loom-agent plan execute APPROVAL_ID
LOOM_AGENT_DATA_DIR=/tmp/my-agent .venv/bin/loom-agent budget
LOOM_AGENT_DATA_DIR=/tmp/my-agent .venv/bin/loom-agent stop
LOOM_AGENT_DATA_DIR=/tmp/my-agent .venv/bin/loom-agent resume
```

Plans bind a goal, ordered effects, estimated costs, and a diff summary to a SHA-256 hash.
Changes pause execution and require a new approval. Effects are `read`, `propose`, `write`,
`external`, and `irreversible`; the last always needs an explicit approval. Daily hard limits are
¥5, three reaches, three approvals, and three digest items; the kernel clamps configured values
to those ceilings. Exceeded budgets are journaled and rejected or queued explicitly. `stop`
blocks every write-or-higher action until `resume` is issued. `loom-agent update` only records a
user-triggered notification; it never downloads or replaces itself silently.

Other CLI surfaces: `plan show`, `approvals show`, `approvals reject`,
`memory list/show/correct/forget`, `journal verify`, `status`, and the offline Studio view
`loom-agent studio`, which renders the same journal-backed approval inbox and receipt commands.
Execution remains application- and CLI-owned because this repository has no framework Studio mount
point.

## Connectors

| Connector | Read surface | Default | Send/write | Verification boundary |
| --- | --- | --- | --- | --- |
| Feishu | calendar/tasks via fake `lark-cli` | off | draft-only plan | fake CLI; no tenant |
| DingTalk | calendar/tasks via fake `dws` | off | draft-only plan | fake CLI; no tenant |
| IMAP | read-only mailbox search; credentials via env reference | off | draft-only plan | fake IMAP; no mailbox |
| ICS | local read-only parser with RRULE subset | config-controlled | none | local fixtures |

Enabled connector materials are external, journaled with citations, and never promoted to memory
automatically. Digest integration uses the same citation-bearing Material path. Real tenant
credentials, external sends, and production mailbox behavior remain unverified.

To enable connectors for a digest run, set the corresponding environment variable:
`LOOM_FEISHU_CLI=/path/to/lark-cli`, `LOOM_DINGTALK_CLI=/path/to/dws`, or `LOOM_IMAP_HOST=imap.example`
together with `LOOM_IMAP_USER` and `LOOM_IMAP_PASSWORD_REF` (the latter names an environment
variable containing the password). Unset variables keep the connector disabled.

IMAP `UNSEEN` is an IMAP search criterion, not a full-text `TEXT` search; mail summaries are
explicit placeholders containing only the message id, and the timestamp is intentionally empty
until read-only metadata fetch is implemented. IMAP search uses a 10-second connection timeout,
empty queries return no results without connecting, and login/select/search status failures are
journaled as a skipped source; logout is attempted in all cases.

The first Feishu phase uses an injected `lark-cli` subprocess adapter. Its manifest is disabled by
default and permits only `calendar.list` and `tasks.list`, with each material carrying a
`feishu:<kind>:<id>` citation and a journal record. `--as user` and `--as bot` identities are
mutually exclusive and never share credentials. Message sending is draft-only: it creates a
`propose` plan hash and approval interface; no unapproved send path exists and this phase never
sends to a real tenant. Deterministic fake-CLI tests cover the adapter and fail-closed command
errors.

## Architecture and trust boundaries

The durable path is intentionally small:

```text
read-only sources ──> digest WorkflowSpec/Runner ──> hash-chained journal
                              │                              │
                              └──────────────> digest JSON  │
memory claim ────────────────────────────────────────────────┘
       │
       └──> SQLite claim ledger ──> bounded profile.md projection
```

The journal is the append-only source of truth for approvals, budget reservations, kill-switch
transitions, model outcomes, and claim provenance. SQLite is a queryable projection;
`profile.md` is a bounded active-claim projection. A single-writer file lock protects journal
mutations across CLI processes and foreground scheduler runs. External material is quarantined
as cited input; it is never promoted to long-term memory automatically.

## Local data and deletion

The SQLite ledger, hash-chained JSONL journal, configuration, and generated `profile.md` live in
the data directory. `memory forget ID` previews the closure; `--yes` creates an irreversible
deletion plan that still requires explicit approval and execution. M1 uses irreversible erasure
for journal claim content via an opaque tombstone digest and re-chaining. `budget` reports
today's counters and hard limits.
`memory confirm ID` proposes the approval that promotes a quarantined claim; it supersedes the
active claim it contradicts and refuses external material. A claim may carry an expiry, and the
profile archives the oldest active claims in the ledger once it reaches its budget.

Export and trust reports are read-only library calls: `loom_agent.export.bundle` / `bundle_json`
return a redacted snapshot of claims, approval receipts, budget counters, and kill-switch state,
and `loom_agent.trust_report.report` returns journal chain validity, status counts, budget
headroom, and denial counts. Neither appends to the journal and neither has a CLI subcommand yet.
Shutdown/removal remains planned for M5.

## Selective client base

The client base under `clients/loom-agent/` is cloned from nanoMuse at the commit recorded in
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md), with the upstream GPL-3.0-or-later notices
retained. The selective maintenance policy freezes the imported client for use, while incremental
product work continues in the Python governance kernel and Chinese connectors. Relay persistence
of content is a known difference handled by the opt-in route-only layer. Internal nanoMuse module
names remain where they are part of upstream paths or protocols; visible Web and package branding
is loom-agent. The Android build remains blocked by the imported `:rclone:` dependency.

## Release preparation and known gaps

This repository documents preparation only. No npm package has been published and no release tag
has been created. npm/PyInstaller/CI packaging files are draft preparation assets; platform
packages are placeholders until separately built and reviewed. Before a release, validate both
platform binaries, review the SHA-256 manifest, verify the `@loom-community` scope, and obtain
explicit confirmation before publishing. See
[docs/release-checklist.md](docs/release-checklist.md).

Known gaps: real-tenant connector behavior and real-phone approval UX are unverified (the P6
captures in [docs/p6-mobile-true-service-evidence.md](docs/p6-mobile-true-service-evidence.md) are
browser evidence from a local service, not real-phone evidence); the M4 14-day experiment has not
started; Studio is an offline journal-backed receipt view with no framework mount point; the
Linux binary and real external egress remain unverified locally; and the real-model evidence is a
single digest smoke, not a model-quality evaluation.

## Documentation and ecosystem

- [loom-agent guide](https://loom-community.github.io/docs/loom-agent/) on the bilingual tutorial
  site ([中文](https://loom-community.github.io/docs/zh/loom-agent/)).
- In-repository docs: [architecture](docs/architecture.md),
  [security model](docs/security-model.md), [governance portability](docs/governance-portability.md),
  [P2 injection report](docs/p2-injection-report.md), [P4 relay report](docs/p4-relay-report.md),
  [P6 preparation](docs/p6-preparation.md),
  [mobile approval design](docs/mobile-approval-design.md),
  [14-day experiment protocol](docs/experiment.md), [release checklist](docs/release-checklist.md).
- [`loom`](https://github.com/loom-community/loom) — the runtime that provides the journal, policy
  gate, and budget semantics (`pip install loom-runtime`).
- [`loom-code`](https://github.com/loom-community/loom-code) — governed Rust coding agent.
- [`loom-evolve`](https://github.com/loom-community/loom-evolve) — evolution engine; this
  repository is the decision layer for when and what to evolve.

## License

GPL-3.0-only. Upstream nanoMuse notices are preserved in
[THIRD_PARTY_NOTICES.md](THIRD_PARTY_NOTICES.md).

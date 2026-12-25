# loom-agent

`loom-agent` is a multi-endpoint personal agent with a LOOM (Loop Orchestration & Operations Management) governance kernel. This repository contains the Python governance
kernel and its auditable memory ledger, local digest, plan-bound approvals, effect gates,
capability grants, dual daily budgets, and file-backed kill switch. The selective nanoMuse
multi-endpoint base and connector surfaces are separate product layers; this Python package is
the governance kernel, not the product UI.

The project is licensed under GPL-3.0-only. See `THIRD_PARTY_NOTICES.md` for the source
tracking policy for future copied components.

## P2 governance status

The P2 runtime boundary is enforced and covered by deterministic evidence:

- source is classified at runtime, and external material is quarantined;
- tool pricing comes from the registered tool class, never model arguments;
- `supersedes` maps runtime memory ids to kernel claim ids;
- the kernel ledger is written before the runtime projection;
- standing grants persist their tool, scope, target, conversation, and parameter hash;
- journal verification and replay detect tampering and restore claim state.

The evidence is `67` P2/Sentinel tests, `106` kernel regression tests, and the reproducible
journal replay command in `docs/p2-injection-report.md`. The kernel suite has since grown;
`.venv/bin/pytest -q` reports `154 passed, 3 skipped` on `loom-runtime==0.0.12`, where the skips
are the optional WebUI behaviour tests that need the imported client runtime.

## Connector matrix

| Connector | Read surface | Default | Send/write | Verification boundary |
| --- | --- | --- | --- | --- |
| Feishu | calendar/tasks via fake `lark-cli` | off | draft-only plan | fake CLI; no tenant |
| DingTalk | calendar/tasks via fake `dws` | off | draft-only plan | fake CLI; no tenant |
| IMAP | read-only mailbox search; credentials via env reference | off | draft-only plan | fake IMAP; no mailbox |
| ICS | local read-only parser with RRULE subset | config-controlled | none | local fixtures |

Enabled connector materials are external, journaled with citations, and never promoted to
memory automatically. Digest integration uses the same citation-bearing Material path; real
tenant credentials, external sends, and production mailbox behavior remain unverified.

To explicitly enable connectors for a digest run, set the corresponding environment variable:
`LOOM_FEISHU_CLI=/path/to/lark-cli`, `LOOM_DINGTALK_CLI=/path/to/dws`, or
`LOOM_IMAP_HOST=imap.example` together with `LOOM_IMAP_USER` and
`LOOM_IMAP_PASSWORD_REF` (the latter names an environment variable containing the password).
IMAP `UNSEEN` is an IMAP search criterion, not a full-text `TEXT` search; mail summaries are
explicit placeholders containing only the message id and timestamp is intentionally empty until
read-only metadata fetch is implemented.
Unset variables keep the connector disabled. IMAP search uses a 10-second connection timeout,
empty queries return no results without connecting, and login/select/search status failures are
journaled as a skipped source; logout is attempted in all cases.

## P3 Feishu connector (read-only first)

The first Feishu connector phase uses an injected `lark-cli` subprocess adapter. Its manifest
is disabled by default and permits only `calendar.list` and `tasks.list`, with each material
carrying a `feishu:<kind>:<id>` citation and a journal record. `--as user` and `--as bot`
identities are mutually exclusive and never share credentials. Message sending is draft-only:
it creates a `propose` plan hash and approval interface; no unapproved send path exists and this
phase never sends to a real tenant. Deterministic fake-CLI tests cover the adapter and fail-closed
command errors. Real tenant credentials are intentionally not part of the repository.

## Selective client base

The client base under `clients/loom-agent/` is cloned from nanoMuse at the commit recorded
in `THIRD_PARTY_NOTICES.md`, with the upstream GPL-3.0-or-later notices retained. The
selective maintenance policy freezes the imported client for use, while incremental product
work continues in the Python governance kernel and Chinese connectors. Relay persistence of
content is a known difference reserved for P4. Internal nanoMuse module names remain where
they are part of upstream paths or protocols; visible Web and package branding is
loom-agent.

The package declares the published PyPI runtime `loom-runtime>=0.0.10,<0.1`; `uv.lock` pins
the published 0.0.12 artifact. The sibling `../loom` checkout remains useful for framework
development, but is not a runtime dependency of this package.

## Status

`loom-agent` is in development and has not been published to npm or PyPI. No release is being
claimed here. The selective nanoMuse base and the Python governance kernel are active development
surfaces. See the [LOOM documentation site](https://loom-community.github.io/docs/loom-agent/)
for the bilingual guide.

## Development

Requires Python 3.12+ and `uv`. The published LOOM runtime is pinned through
`loom-runtime>=0.0.10,<0.1`.

Real-model digest status: a one-off real-model digest smoke ran on 2026-12-25 against
`loom-runtime==0.0.12` with the endpoint and key injected only through environment variables;
usage accounting was recorded (see `docs/real-model-digest-evidence.md`). ScriptedModel remains
the default offline path. Do not place a key in config, journal, docs, or the repository.

```sh
.venv/bin/pytest -q
.venv/bin/ruff check .
.venv/bin/python examples/quickstart.py
LOOM_AGENT_DATA_DIR=/tmp/my-agent .venv/bin/loom-agent init
```

`init` defaults to `~/.loom/agent/`, disables all three sources (`local_files`, `ics`,
`web_search`), and configures a digest at 08:30 with at most three entries. Edit
`config.toml` to enable sources: `local_files` takes explicit text/Markdown paths under
the data directory; `ics` takes local calendar paths under that directory and reads future
events; `web_search` requires a query and network access via LOOM's existing `ddgs` dependency.
Sources are read-only; external material never becomes long-term memory automatically.

ICS parsing covers a declared basic subset: `VEVENT` blocks with
`DTSTART`/`DTEND`/`SUMMARY` (UTC, `TZID` via the system tz database, and all-day
`VALUE=DATE`), plus `RRULE` `FREQ=DAILY|WEEKLY` with `INTERVAL`/`COUNT`/`UNTIL`
expanded inside the future window. Anything outside that subset (other `FREQ`
values, `BY*` parts, malformed dates, unknown time zones, missing `DTSTART`)
fails closed: the digest reports the source as skipped with an explicit
diagnostic in the result and journal instead of silently dropping events.

```sh
LOOM_AGENT_DATA_DIR=/tmp/my-agent .venv/bin/loom-agent digest
LOOM_AGENT_DATA_DIR=/tmp/my-agent .venv/bin/loom-agent journal verify
LOOM_AGENT_DATA_DIR=/tmp/my-agent .venv/bin/loom-agent run
```

`digest` prints JSON, journals outcomes and, when material is available and the script gate
allows it, writes `digests/YYYY-MM-DD.json`. The gate suppresses empty, quiet, or
already-generated days without calling the model; the journal records suppression and
source diagnostics. A real endpoint is rejected when its cost is not bounded by the
configured daily budget. Untrusted text is quarantined and cannot authorize a write or
external action. `run` polls the configured daily time and local-file mtimes while in
the foreground; Ctrl-C stops it. A single-writer file lock keeps only one `run` holder per
data directory. Local-file polling compares SHA-256 content hashes alongside metadata, so
same-size rewrites on coarse-mtime filesystems still trigger an event. Triggered runs still
honor the daily gate. No background service is installed. The default model is a keyless
`ScriptedModel` for an offline
end-to-end demonstration, **not** a real-model evaluation. To use a real OpenAI-compatible
endpoint, provide `LOOM_MODEL_BASE_URL`, `LOOM_MODEL_API_KEY` (or `OPENAI_API_KEY`), and
`LOOM_MODEL` through the environment. Never put credentials in the config or data files.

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

The journal is the append-only source of truth for approvals, budget reservations, kill
switch transitions, model outcomes, and claim provenance. SQLite is a queryable projection;
`profile.md` is a bounded active-claim projection. A single-writer file lock protects
journal mutations across CLI processes and foreground scheduler runs. External material is
quarantined as cited input; it is never promoted to long-term memory automatically.

## Release preparation and known gaps

This repository currently documents preparation only. No npm package has been published and
no release tag has been created. npm/PyInstaller/CI packaging files are draft preparation
assets; platform packages are placeholders until separately built and reviewed. Before a
release, validate both platform binaries, review the SHA-256 manifest, verify the
`@loom-community` scope, and obtain explicit confirmation before publishing.

Known gaps are explicit: a real-model digest has not been run because no endpoint was
configured; Studio is an offline journal-backed receipt view with no framework mount point;
the M4 14-day experiment is not started; and the Linux binary plus real external egress
remain unverified locally.

## M3 plans, approvals, budgets, and stop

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
`external`, and `irreversible`. The latter always needs an explicit approval. Daily hard
limits are ¥5, three reaches, three approvals, and three digest items. Exceeded budgets
are journaled and rejected or queued explicitly. `stop` blocks every write-or-higher action
until `resume` is issued. `loom-agent update` only records a user-triggered notification;
it never downloads or replaces itself silently. The offline Studio view is `loom-agent studio`. It renders the
same journal-backed approval inbox and receipt commands. Execution remains application and
CLI owned because this repository has no framework Studio mount point.

## Local data and deletion

The SQLite ledger, hash-chained JSONL journal, configuration, and generated `profile.md`
are stored in the data directory. `memory forget ID` previews the closure; `--yes` creates an
irreversible deletion plan that still requires explicit approval and execution. M1 uses
irreversible erasure for journal claim content via an opaque tombstone digest and re-chaining. `budget` reports today's counters and hard limits. Export
 and trust reports are implemented as read-only library calls: `loom_agent.export.bundle` /
 `bundle_json` return a redacted snapshot of claims, approval receipts, budget counters, and
 kill-switch state, and `loom_agent.trust_report.report` returns journal chain validity, status
 counts, budget headroom, and denial counts. Neither appends to the journal and neither has a CLI
 subcommand yet. Shutdown/removal remains planned for M5. M4 experiments are outside this
 release.

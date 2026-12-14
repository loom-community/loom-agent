# loom-agent

M2 personal LOOM agent: an auditable M1 memory ledger plus a local daily digest workflow
and foreground scheduler. This is not a daemon or installed system service.

## Development

Requires Python 3.12+ and `uv`. The development checkout depends on sibling `../loom`;
when its package metadata is different, use the already provisioned `.venv` for tests.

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
source diagnostics. `run` polls the configured daily time and local-file mtimes while in
the foreground; Ctrl-C stops it. A single-writer file lock keeps only one `run` holder per
data directory. Local-file polling compares SHA-256 content hashes alongside metadata, so
same-size rewrites on coarse-mtime filesystems still trigger an event. Triggered runs still
honor the daily gate. No background service is installed. The default model is a keyless
`ScriptedModel` for an offline
end-to-end demonstration, **not** a real-model evaluation. To use a real OpenAI-compatible
endpoint, provide `LOOM_MODEL_BASE_URL`, `LOOM_MODEL_API_KEY` (or `OPENAI_API_KEY`), and
`LOOM_MODEL` through the environment. Never put credentials in the config or data files.

## Local data and deletion

The SQLite ledger, hash-chained JSONL journal, configuration, and generated `profile.md`
are stored in the data directory. `memory forget ID` previews the closure; `--yes` applies
it. M1 uses irreversible erasure for journal claim content via an opaque tombstone digest
and re-chaining. `budget` only displays limits; approvals, budget enforcement, and kill
switch are M3. Export, shutdown/removal, and trust reports are planned for M5.

# loom-agent

M1 foundation for a personal LOOM agent. Implemented now: strict TOML configuration,
an append-only hash-chained JSONL journal, a provenance-aware SQLite memory ledger,
profile projection, deletion closure, and a fail-closed CLI. Sources, policy/budget
enforcement, scheduling, workflows, approvals, export, and trust reports belong to later
milestones and are currently documented placeholders only.

## Development

Requires Python 3.12 and `uv`. The development dependency points at the sibling `../loom`
checkout because `loomai` is not published yet; it will switch to the package release later.

```sh
uv sync --group dev
uv run loom-agent init
uv run python examples/quickstart.py
```

`init` creates the configured local data directory (default `~/.loom/agent`) and shows all
proactive defaults; source switches are off. `loom-agent budget` displays limits only—M3
will enforce them.

## Local data and deletion

The SQLite ledger, JSONL journal, configuration, and generated `profile.md` are stored in the
data directory. `memory forget ID` previews the deletion closure; add `--yes` to apply it.
M1 uses equivalent irreversible erasure for journal content: the claim event is replaced by
an opaque tombstone digest and the journal is re-chained, so rebuild cannot recover content.
The audit trail retains only tombstone/hash material. Export and complete shutdown/removal
commands are planned for M5, not implemented here.

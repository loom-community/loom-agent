# P2 governance-kernel injection

The imported runtime now creates `nanomuse.governance.GovernanceBridge` beside the runtime
Sentinel. The bridge owns a `PersonalApp` from `src/loom_agent`, so plans, approvals, journal,
dual budget and STOP state use the same data directory as the runtime.

## Enforcement path

`Sentinel._guard_assessed()` maps each assessed call to a kernel effect. Reads remain readable;
memory updates and file writes are `write`, forget is `irreversible`, and egress is `external`.
After the existing Sentinel decision, the bridge creates an exact plan for the tool arguments,
binds approval to the plan hash and parameter hash, checks the kill switch, reserves the daily
budget, journals authorization, and consumes the call approval once. A changed payload therefore
cannot reuse the approval, and a repeated payload is rejected after consumption. Standing grants
and auto decisions also pin their first parameter hash, so a changed target is denied.

Approval budget semantics are explicit: a newly proposed kernel plan reserves one approval unit;
an existing Sentinel standing grant (`once`, `conversation`, `session`, `24h`, or `always`) does
not create another plan or consume another approval unit. Every authorized call still reserves
its supplied money cost and one reach unit for external effects. Failed reservations leave all
previous counters unchanged and emit `budget_exceeded`.

Memory tools still use the runtime SQLite store for compatibility, but their kernel ledger write
happens first and the runtime SQLite row is linked afterward. Replaces/similar rewrites carry
supersedes, query forget maps every runtime id, external source claims are quarantined, and the
Markdown profile remains a projection, not the authority.
Each projected memory owns its ledger subject (`note:<claim id>`), so a second memory is no
longer filed as a contradiction of the first. An inferred projection carries confidence 0.6
unless a caller supplies one, which keeps it quarantined until a trusted explicit source
promotes it. `Memory.add` honours the kill switch like `correct` and `forget`, and an
`irreversible` call needs its own plan approval: neither auto mode nor a standing grant
exempts it.

## Tests

```text
PYTHONPATH=src:clients/loom-agent .venv/bin/pytest -q clients/loom-agent/tests/test_p2_injection.py
10 passed
PYTHONPATH=src:clients/loom-agent .venv/bin/pytest -q clients/loom-agent/tests/test_p2_injection.py clients/loom-agent/tests/test_sentinel.py clients/loom-agent/tests/test_sentinel_repeated_calls.py
57 passed
.venv/bin/pytest -q
106 passed
```

The P2 tests cover unapproved write/external denial, exact parameter hash binding, approval
consumption on repeat, dual-budget and STOP enforcement, external-memory quarantine, memory
field ownership, profile projection, and a Sentinel budget exception that blocks execution.
Grant and auto decisions pass their scope into the bridge rather than being blanket-denied,
except for `irreversible` calls, which always need their own approval.
Runtime memory supports replaces/similar rewrite and query deletion through the same projection
surface. The runtime package now declares `loom-agent>=0.1.0` as a dependency.

Journal replay demonstration, reproducible from the repository root:

```sh
PYTHONPATH=src .venv/bin/python - <<'PY'
from pathlib import Path
from tempfile import TemporaryDirectory
from loom_agent import Config, PersonalApp
with TemporaryDirectory() as d:
    p = Path(d); app = PersonalApp(Config(data_dir=p))
    cid = app.memory.add("user", "likes", "tea")
    app.journal.append("p2_demo", {"claim_id": cid})
    assert app.journal.verify()
    app.memory.conn.close(); (p / "memory.sqlite").unlink()
    rebuilt = PersonalApp(Config(data_dir=p)); rebuilt.memory.rebuild()
    assert rebuilt.memory.show(cid).object == "tea"
    print("journal_verify=OK replay_claim=tea")
PY
```

Observed output:

```text
journal_verify=OK replay_claim=tea
```

The Sentinel integration suite required the imported runtime's optional dependencies during
local setup; after installing its declared test dependencies, it passed 47 tests. No real model
endpoint is configured; the tests use deterministic kernel objects and do not request credentials.

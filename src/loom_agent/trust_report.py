"""M5 trust report: governance evidence derived from the journal and ledger."""
from __future__ import annotations

from collections import Counter
from datetime import UTC, datetime
from typing import Any

from .journal import redact

_DENIAL_KINDS = ("budget_exceeded", "approval_budget_exceeded", "approval_expired_denied",
                 "digest_failure", "connector_denied", "connector_failure", "relay_route_denied",
                 "plan_failed", "proactive_suppressed", "scheduler_suppressed")


def report(app: Any) -> dict[str, Any]:
    """Summarize chain integrity, claim/approval status, budget headroom, and denials.

    Read-only: the journal is verified and counted but never appended to.
    """
    kinds = Counter(record["kind"] for record in app.journal.records())
    claim_status = Counter(claim.status for claim in app.memory.list(True))
    approval_status = Counter(approval.status for approval in app.approvals.list())
    snapshot = app.budget.snapshot()
    limits = app.budget.limits
    return redact({
        "generated_at": datetime.now(UTC).isoformat(),
        "journal": {"valid": app.journal.verify(), "records": sum(kinds.values()),
                    "kinds": dict(kinds)},
        "claims": dict(claim_status),
        "approvals": dict(approval_status),
        "budget": {"used": snapshot, "limits": limits,
                   "headroom": {key: limits[key] - snapshot[key] for key in limits}},
        "kill_switch_active": app.switch.is_stopped(),
        "denials": {kind: kinds.get(kind, 0) for kind in _DENIAL_KINDS if kinds.get(kind)},
        "blocked_by_kill_switch": sum(1 for record in app.journal.records()
                                      if record["kind"] == "kill_switch"
                                      and record["payload"].get("state") == "blocked"),
    })

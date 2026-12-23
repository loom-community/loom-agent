"""M5 export: a redacted, read-only bundle of the durable governance state."""
from __future__ import annotations

from dataclasses import asdict
from datetime import UTC, datetime
from typing import Any

from .journal import canonical, redact


def bundle(app: Any) -> dict[str, Any]:
    """Snapshot claims, approval receipts, budget counters, and kill-switch state.

    Read-only: nothing is journaled, mutated, or written by this function. Secret-shaped
    values are redacted here even though the journal already redacts on append, because an
    export leaves the data directory.
    """
    claims = [asdict(claim) for claim in app.memory.list(True)]
    approvals = [{"approval_id": approval.approval_id, "plan_hash": approval.plan_hash,
                  "goal": approval.plan.goal, "diff_summary": approval.plan.diff_summary,
                  "status": approval.status, "expires_at": approval.expires_at,
                  "steps": [step.as_dict() for step in approval.plan.steps]}
                 for approval in app.approvals.list()]
    return redact({
        "exported_at": datetime.now(UTC).isoformat(),
        "claims": {"active": [claim for claim in claims if claim["status"] == "active"],
                   "quarantine": [claim for claim in claims if claim["status"] == "quarantine"]},
        "approvals": approvals,
        "budget": {"snapshot": app.budget.snapshot(), "limits": app.budget.limits},
        "kill_switch_active": app.switch.is_stopped(),
    })


def bundle_json(app: Any) -> str:
    """Canonical text form of ``bundle`` for byte-stable transport and diffing."""
    return canonical(bundle(app))

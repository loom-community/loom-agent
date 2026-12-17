"""P6 preparation: approval cards, feedback, and proactive reach accounting."""
from __future__ import annotations

from dataclasses import dataclass
from html import escape
from typing import Any

from .budget_ext import BudgetExceeded, DualBudget
from .journal import Journal
from .kill_switch import KillSwitch


@dataclass(frozen=True)
class ApprovalCard:
    approval_id: str
    plan_hash: str
    goal: str
    effect: str
    status: str
    expires_at: str
    budget: dict[str, Any]
    kill_switch_active: bool

    def render_html(self) -> str:
        return (f"<article data-approval='{escape(self.approval_id)}'>"
                f"<h2>{escape(self.goal)}</h2><code>{escape(self.plan_hash)}</code>"
                f"<p>effect={escape(self.effect)} status={escape(self.status)}</p>"
                f"<p>expires={escape(self.expires_at)} kill_switch={self.kill_switch_active}</p>"
                f"<p>budget_money={self.budget.get('money', 0)} budget_reach={self.budget.get('reach', 0)}</p></article>")


class ProactiveMeter:
    def __init__(self, journal: Journal, budget: DualBudget, kill_switch: KillSwitch, approvals=None):
        self.journal, self.budget, self.kill_switch, self.approvals = journal, budget, kill_switch, approvals

    def record_feedback(self, *, useful: bool, intrusive: bool, reason: str = "") -> None:
        self.journal.append("proactive_feedback", {"useful": useful, "intrusive": intrusive, "reason": reason})

    def reserve_reach(self, *, approval_id: str, cost: float = 0.0) -> bool:
        approval = self.approvals.show(approval_id) if self.approvals is not None else None
        if approval is not None:
            try:
                approval = self.approvals.require_approved(approval.plan, approval_id)
            except PermissionError:
                self.journal.append("proactive_suppressed", {"approval_id": approval_id,
                                                              "reason": "approval_expired_or_invalid"})
                raise
        if approval is None or approval.status != "approved":
            raise PermissionError("approved plan required for proactive reach")
        try:
            self.kill_switch.require("external")
            self.budget.reserve(reach=1, money=cost)
        except (BudgetExceeded, PermissionError) as exc:
            self.journal.append("proactive_suppressed", {"approval_id": approval_id, "reason": type(exc).__name__})
            return False
        self.journal.append("proactive_reach", {"approval_id": approval_id})
        return True


def card_from_approval(approval: Any, budget: DualBudget, kill_switch: KillSwitch) -> ApprovalCard:
    expiry = getattr(approval, "expires_at", "")
    step = approval.plan.steps[0]
    return ApprovalCard(approval.approval_id, approval.plan_hash, approval.plan.goal,
                        step.effect, approval.status, expiry, budget.snapshot(), kill_switch.is_stopped())

"""M3 approval plans: durable proposal records without executing actions."""
from __future__ import annotations

import hashlib
import math
import re
import uuid
from contextlib import nullcontext
from copy import deepcopy
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

from .budget_ext import BudgetExceeded
from .journal import Journal, canonical

_SECRET = re.compile(r"(?i)(api[_-]?key|access[_-]?token|password|secret|authorization)")
_ALLOWED_STATUSES = {"pending", "approved", "rejected", "executing", "completed", "failed", "paused", "expired"}
_EXECUTION_STATUSES = {"executing", "completed", "failed", "paused"}
_TERMINAL_STATUSES = {"rejected", "completed", "failed", "expired"}
_EFFECTS = {"read", "propose", "write", "external", "irreversible"}


def _reject_secrets(value: Any) -> None:
    if isinstance(value, dict):
        for key, item in value.items():
            if _SECRET.search(str(key)):
                raise ValueError("plan contains secret-like field")
            _reject_secrets(item)
    elif isinstance(value, (list, tuple)):
        for item in value:
            _reject_secrets(item)
    elif isinstance(value, str) and _SECRET.search(value):
        raise ValueError("plan contains secret-like text")


@dataclass(frozen=True)
class PlanStep:
    description: str
    effect: str
    cost: float
    payload: dict[str, Any] = field(default_factory=dict)

    def __post_init__(self) -> None:
        if not isinstance(self.description, str) or not self.description.strip():
            raise ValueError("step description must be non-empty")
        if self.effect not in _EFFECTS:
            raise ValueError("step effect is invalid")
        if isinstance(self.cost, bool) or not isinstance(self.cost, (int, float)):
            raise TypeError("step cost must be a finite non-negative number")
        if not math.isfinite(float(self.cost)) or self.cost < 0:
            raise ValueError("step cost must be a finite non-negative number")
        if not isinstance(self.payload, dict):
            raise TypeError("step payload must be a dict")
        _reject_secrets(self.payload)
        object.__setattr__(self, "payload", deepcopy(self.payload))

    def as_dict(self) -> dict[str, Any]:
        return {"description": self.description, "effect": self.effect,
                "cost": self.cost, "payload": self.payload}


@dataclass(frozen=True)
class Plan:
    goal: str
    steps: tuple[PlanStep, ...]
    diff_summary: str

    def __post_init__(self) -> None:
        if not isinstance(self.goal, str) or not self.goal.strip():
            raise ValueError("plan goal must be non-empty")
        if not isinstance(self.steps, tuple):
            object.__setattr__(self, "steps", tuple(self.steps))
        if not self.steps:
            raise ValueError("plan must contain at least one step")
        if not isinstance(self.diff_summary, str):
            raise TypeError("diff_summary must be text")
        _reject_secrets(self.as_dict())
        object.__setattr__(self, "steps", tuple(PlanStep(s.description, s.effect, s.cost, s.payload)
                                                 for s in self.steps))

    @property
    def hash(self) -> str:
        return hashlib.sha256(canonical(self.as_dict()).encode("utf-8")).hexdigest()

    def as_dict(self) -> dict[str, Any]:
        return {"goal": self.goal, "steps": [step.as_dict() for step in self.steps],
                "diff_summary": self.diff_summary}

    @classmethod
    def from_dict(cls, value: dict[str, Any]) -> Plan:
        if not isinstance(value, dict) or set(value) != {"goal", "steps", "diff_summary"}:
            raise TypeError("plan must be a dict")
        if not isinstance(value["goal"], str) or not isinstance(value["diff_summary"], str):
            raise TypeError("plan goal and diff_summary must be text")
        if not isinstance(value["steps"], list):
            raise TypeError("plan steps must be a list")
        try:
            steps = tuple(PlanStep(**step) for step in value["steps"]
                          if isinstance(step, dict) and set(step) ==
                          {"description", "effect", "cost", "payload"})
            if len(steps) != len(value["steps"]):
                raise TypeError("invalid plan step shape")
            return cls(value["goal"], steps, value["diff_summary"])
        except (KeyError, TypeError, ValueError) as exc:
            raise ValueError("invalid plan shape") from exc


@dataclass(frozen=True)
class Approval:
    approval_id: str
    plan_hash: str
    plan: Plan
    status: str = "pending"
    expires_at: str = ""


class ApprovalStore:
    def __init__(self, journal: Journal, budget: Any = None):
        self.journal = journal
        self.budget = budget
        self._approvals: dict[str, Approval] = {}
        self._load()

    def _load(self) -> None:
        for record in self.journal.records():
            payload = record.get("payload", {})
            if record.get("kind") == "approval_created":
                try:
                    approval = Approval(payload["approval_id"], payload["plan_hash"],
                                        Plan.from_dict(payload["plan"]), "pending", payload.get("expires_at", ""))
                    self._approvals[approval.approval_id] = approval
                except (KeyError, ValueError, TypeError):
                    continue
            elif record.get("kind") in {"approval_transition", "approval_decision"}:
                ident = payload.get("approval_id")
                if ident in self._approvals and payload.get("status") in _ALLOWED_STATUSES:
                    old = self._approvals[ident]
                    self._approvals[ident] = Approval(old.approval_id, old.plan_hash, old.plan,
                                                       payload["status"], old.expires_at)
        for approval in list(self._approvals.values()):
            if approval.status == "pending" and approval.expires_at and datetime.now(UTC) >= datetime.fromisoformat(approval.expires_at):
                if self.budget is not None:
                    self.budget.release(approvals=1)
                self._set(approval, "expired")

    def _lock(self):
        locked = getattr(self.journal, "locked", None)
        return locked() if callable(locked) else nullcontext()

    def _reject_expired(self, approval: Approval, entry: str) -> None:
        if approval.status == "expired" or (approval.expires_at and
                datetime.now(UTC) >= datetime.fromisoformat(approval.expires_at)):
            self.journal.append("approval_expired_denied", {"approval_id": approval.approval_id,
                                                             "entry": entry})
            if approval.status != "expired":
                if approval.status == "pending" and self.budget is not None:
                    self.budget.release(approvals=1)
                self._set(approval, "expired")
            raise PermissionError("approval expired")

    def create(self, plan: Plan) -> Approval:
        if not isinstance(plan, Plan):
            raise TypeError("create expects Plan")
        with self._lock():
            self._load()
            try:
                if self.budget is not None:
                    self.budget.reserve(approvals=1)
            except BudgetExceeded:
                self.journal.append("approval_budget_exceeded", {"plan_hash": plan.hash})
                raise
            captured = Plan.from_dict(plan.as_dict())
            expiry = (datetime.now(UTC) + timedelta(hours=24)).isoformat()
            approval = Approval(str(uuid.uuid4()), captured.hash, captured, "pending", expiry)
            self.journal.append("approval_created", {"approval_id": approval.approval_id,
                              "plan_hash": approval.plan_hash, "plan": plan.as_dict(), "expires_at": expiry})
            self._approvals[approval.approval_id] = approval
        return approval

    def list(self) -> list[Approval]:
        with self._lock():
            self._load()
            return list(self._approvals.values())

    def show(self, approval_id: str) -> Approval | None:
        with self._lock():
            self._load()
            return self._approvals.get(approval_id)

    def approve(self, approval_id: str, plan_hash: str) -> bool:
        with self._lock():
            self._load()
            approval = self._require(approval_id)
            self._reject_expired(approval, "approve")
            if approval.status != "pending":
                raise PermissionError("approval is not pending; create a new approval")
            if approval.plan_hash != plan_hash:
                raise PermissionError("plan hash mismatch")
            self._set(approval, "approved", kind="approval_decision")
            return True

    def expire(self, approval_id: str) -> None:
        with self._lock():
            approval = self._require(approval_id)
            if approval.status in _TERMINAL_STATUSES:
                raise PermissionError("approval is terminal")
            if approval.status == "executing":
                raise PermissionError("executing approval cannot expire")
            if approval.status == "pending" and self.budget is not None:
                self.budget.release(approvals=1)
            self._set(approval, "expired")

    def reject(self, approval_id: str) -> bool:
        with self._lock():
            self._load()
            approval = self._require(approval_id)
            if approval.status in _TERMINAL_STATUSES:
                raise PermissionError("approval is terminal")
            if approval.status == "pending" and self.budget is not None:
                self.budget.release(approvals=1)
            self._set(approval, "rejected", kind="approval_decision")
            return True

    def require_approved(self, plan: Plan, approval_id: str | None = None) -> Approval:
        with self._lock():
            self._load()
            candidates = [self._require(approval_id)] if approval_id else list(self._approvals.values())
            for approval in candidates:
                self._reject_expired(approval, "require_approved")
                if approval.plan_hash == plan.hash and approval.status == "approved":
                    return approval
            candidate = self._approvals.get(approval_id) if approval_id else next(
                (item for item in self._approvals.values() if item.status == "approved"), None)
            if candidate and candidate.plan_hash != plan.hash:
                self._set(candidate, "paused")
                raise PermissionError("plan hash mismatch; approval paused")
            raise PermissionError("approved plan required")

    def transition(self, approval_id: str, status: str) -> Approval:
        if status not in _EXECUTION_STATUSES:
            raise ValueError("execution status must be executing/completed/failed/paused")
        with self._lock():
            self._load()
            approval = self._require(approval_id)
            self._reject_expired(approval, "transition")
            if approval.status in _TERMINAL_STATUSES:
                raise PermissionError("terminal approval cannot be replayed")
            if status == "executing" and approval.status != "approved":
                raise PermissionError("approval must be approved before execution")
            if status in {"completed", "failed"} and approval.status != "executing":
                raise PermissionError("approval must be executing before completion")
            if approval.status == "paused" and status != "paused":
                raise PermissionError("paused approval requires a new approval")
            self._set(approval, status)
            return self._approvals[approval_id]

    def _require(self, approval_id: str) -> Approval:
        approval = self.show(approval_id)
        if approval is None:
            raise KeyError(approval_id)
        return approval

    def _set(self, approval: Approval, status: str, *, kind: str = "approval_transition") -> None:
        updated = Approval(approval.approval_id, approval.plan_hash, approval.plan, status,
                           approval.expires_at)
        with self._lock():
            self.journal.append(kind, {"approval_id": approval.approval_id,
                                       "plan_hash": approval.plan_hash, "status": status})
        self._approvals[approval.approval_id] = updated

"""ApprovalStore contract tests; action execution is deliberately out of scope."""
from dataclasses import replace

import pytest

from loom_agent.approvals import ApprovalStore, Plan, PlanStep
from loom_agent.budget_ext import BudgetExceeded, DualBudget
from loom_agent.journal import Journal


def make_plan():
    return Plan("review", (PlanStep("read", "read", 0), PlanStep("send", "external", 1.0)), "two steps")


def test_plan_hash_round_trip_and_payload_binding():
    plan = make_plan()
    assert Plan.from_dict(plan.as_dict()).hash == plan.hash
    assert replace(plan, diff_summary="changed").hash != plan.hash
    with pytest.raises((TypeError, ValueError)):
        Plan.from_dict({"goal": "x", "steps": [], "diff_summary": "", "extra": 1})
    with pytest.raises((TypeError, ValueError)):
        Plan.from_dict({"goal": "x", "steps": [{"description": "x", "effect": "unknown",
                                                   "cost": 0, "payload": {}}],
                        "diff_summary": ""})


def test_create_approve_list_show_and_require(tmp_path):
    journal = Journal(tmp_path / "journal.jsonl")
    store = ApprovalStore(journal)
    plan = make_plan()
    approval = store.create(plan)
    original = plan.as_dict()
    assert approval.status == "pending" and store.show(approval.approval_id) == approval
    assert store.list() == [approval]
    assert store.approve(approval.approval_id, plan.hash) is True
    assert store.require_approved(plan).status == "approved"
    assert plan.as_dict() == original
    assert journal.verify()


def test_tampered_plan_pauses_and_requires_reapproval(tmp_path):
    store = ApprovalStore(Journal(tmp_path / "journal.jsonl"))
    plan = make_plan()
    approval = store.create(plan)
    store.approve(approval.approval_id, plan.hash)
    changed = replace(plan, goal="changed")
    with pytest.raises(PermissionError, match="plan hash"):
        store.require_approved(changed, approval.approval_id)
    assert store.show(approval.approval_id).status == "paused"


def test_reject_and_execution_transitions_cannot_replay(tmp_path):
    store = ApprovalStore(Journal(tmp_path / "journal.jsonl"))
    rejected = store.create(make_plan())
    store.reject(rejected.approval_id)
    with pytest.raises(PermissionError):
        store.transition(rejected.approval_id, "executing")
    approved = store.create(make_plan())
    store.approve(approved.approval_id, approved.plan_hash)
    assert store.transition(approved.approval_id, "executing").status == "executing"
    assert store.transition(approved.approval_id, "completed").status == "completed"
    with pytest.raises(PermissionError, match="terminal|replay"):
        store.transition(approved.approval_id, "executing")
    with pytest.raises(PermissionError, match="terminal"):
        store.reject(approved.approval_id)


def test_plan_rejects_secrets_and_illegal_cost():
    with pytest.raises(ValueError):
        PlanStep("x", "write", -1)
    with pytest.raises(ValueError):
        PlanStep("x", "write", float("nan"))
    with pytest.raises(ValueError, match="secret"):
        PlanStep("x", "write", 1, {"nested": [{"api_key": "test"}]})


def test_rejected_pending_proposal_refunds_slot_but_approved_still_counts(tmp_path):
    journal = Journal(tmp_path / "journal.jsonl")
    budget = DualBudget(1, 1, 1, 1, journal=journal)
    store = ApprovalStore(journal, budget)
    rejected = store.create(make_plan())
    store.reject(rejected.approval_id)
    assert budget.snapshot()["approvals"] == 0
    with pytest.raises(PermissionError, match="terminal"):
        store.reject(rejected.approval_id)
    assert budget.snapshot()["approvals"] == 0
    replacement = store.create(make_plan())
    store.approve(replacement.approval_id, replacement.plan_hash)
    assert budget.snapshot()["approvals"] == 1
    store.transition(replacement.approval_id, "executing")
    assert budget.snapshot()["approvals"] == 1
    assert DualBudget(1, 1, 1, 1, journal=journal).snapshot()["approvals"] == 1
    with pytest.raises(BudgetExceeded):
        store.create(make_plan())


def test_expired_pending_proposal_refunds_slot_and_replays_durably(tmp_path):
    journal = Journal(tmp_path / "journal.jsonl")
    budget = DualBudget(1, 1, 1, 1, journal=journal)
    store = ApprovalStore(journal, budget)
    approval = store.create(make_plan())
    store.expire(approval.approval_id)
    assert budget.snapshot()["approvals"] == 0
    assert DualBudget(1, 1, 1, 1, journal=journal).snapshot()["approvals"] == 0
    with pytest.raises(PermissionError, match="terminal"):
        store.reject(approval.approval_id)
    assert store.show(approval.approval_id).status == "expired"
    replacement = store.create(make_plan())
    assert replacement.status == "pending"


def test_reloading_expired_pending_proposal_refunds_slot(tmp_path):
    journal = Journal(tmp_path / "journal.jsonl")
    budget = DualBudget(1, 1, 1, 1, journal=journal)
    store = ApprovalStore(journal, budget)
    approval = store.create(make_plan())
    journal.append("approval_created", {"approval_id": approval.approval_id,
                                         "plan_hash": approval.plan_hash,
                                         "plan": approval.plan.as_dict(),
                                         "expires_at": "2000-01-01T00:00:00+00:00"})
    reloaded = ApprovalStore(journal, budget)
    assert reloaded.show(approval.approval_id).status == "expired"
    assert budget.snapshot()["approvals"] == 0
    assert DualBudget(1, 1, 1, 1, journal=journal).snapshot()["approvals"] == 0


def test_completion_and_failure_require_executing_state(tmp_path):
    store = ApprovalStore(Journal(tmp_path / "journal.jsonl"))
    approval = store.create(make_plan())
    store.approve(approval.approval_id, approval.plan_hash)
    for status in ("completed", "failed"):
        with pytest.raises(PermissionError, match="executing"):
            store.transition(approval.approval_id, status)
    assert store.show(approval.approval_id).status == "approved"


def test_expire_cannot_rewrite_terminal_approval(tmp_path):
    store = ApprovalStore(Journal(tmp_path / "journal.jsonl"))
    rejected = store.create(make_plan())
    store.reject(rejected.approval_id)
    with pytest.raises(PermissionError, match="terminal"):
        store.expire(rejected.approval_id)
    assert store.show(rejected.approval_id).status == "rejected"

    completed = store.create(make_plan())
    store.approve(completed.approval_id, completed.plan_hash)
    store.transition(completed.approval_id, "executing")
    store.transition(completed.approval_id, "completed")
    with pytest.raises(PermissionError, match="terminal"):
        store.expire(completed.approval_id)
    assert store.show(completed.approval_id).status == "completed"


def test_expire_cannot_interrupt_executing_approval(tmp_path):
    store = ApprovalStore(Journal(tmp_path / "journal.jsonl"))
    approval = store.create(make_plan())
    store.approve(approval.approval_id, approval.plan_hash)
    store.transition(approval.approval_id, "executing")
    with pytest.raises(PermissionError, match="executing"):
        store.expire(approval.approval_id)
    assert store.show(approval.approval_id).status == "executing"
    assert store.transition(approval.approval_id, "completed").status == "completed"


def test_budget_stop_and_stale_store_cannot_replay(tmp_path):
    journal = Journal(tmp_path / "journal.jsonl")
    budget = DualBudget(1, 1, 1, 1)
    store = ApprovalStore(journal, budget)
    approval = store.create(make_plan())
    with pytest.raises(BudgetExceeded):
        store.create(make_plan())
    assert store.list() == [approval] and budget.snapshot()["approvals"] == 1
    ident = approval.approval_id
    store.approve(ident, approval.plan_hash)
    stale = ApprovalStore(Journal(journal.path))
    store.transition(ident, "executing")
    with pytest.raises(PermissionError):
        stale.transition(ident, "executing")
    with pytest.raises(PermissionError):
        stale.approve(ident, approval.plan_hash)
    store.transition(ident, "failed")
    assert stale.show(ident).status == "failed" and journal.verify()


def test_mutable_payload_cannot_change_record_or_authorize_tampered_plan(tmp_path):
    store = ApprovalStore(Journal(tmp_path / "journal.jsonl"))
    plan = Plan("update", (PlanStep("save", "write", 1, {"path": "a"}),), "write a")
    approval = store.create(plan)
    store.approve(approval.approval_id, plan.hash)
    plan.steps[0].payload["path"] = "b"
    with pytest.raises(PermissionError, match="plan hash"):
        store.require_approved(plan)
    current = store.show(approval.approval_id)
    assert current.status == "paused" and current.plan.hash == approval.plan_hash
    assert current.plan.steps[0].payload == {"path": "a"}
    with pytest.raises(PermissionError):
        store.approve(current.approval_id, current.plan_hash)


def test_journal_redaction_does_not_mutate_plan_payload(tmp_path):
    journal = Journal(tmp_path / "journal.jsonl")
    store = ApprovalStore(journal)
    plan = Plan("safe", (PlanStep("write", "write", 1, {"note": "ordinary"}),), "summary")
    before = plan.as_dict()
    store.create(plan)
    assert plan.as_dict() == before

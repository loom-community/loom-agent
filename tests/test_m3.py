from datetime import UTC, datetime, timedelta

import pytest
from loom.core.types import Action
from loom.workflow import NodeBase, StateField, WorkflowSpec

from loom_agent.approvals import ApprovalStore, Plan, PlanStep
from loom_agent.budget_ext import BudgetExceeded, DualBudget
from loom_agent.journal import Journal
from loom_agent.kill_switch import KillSwitch
from loom_agent.policy_ext import CapabilityGrant, Effect, RuleOfTwo, effect_policy


def test_effect_policy_maps_five_levels_and_irreversible_cannot_be_always_allowed():
    assert [e.value for e in Effect] == ["read", "propose", "write", "external", "irreversible"]
    policy = effect_policy(Effect.irreversible, always_allow=True)
    action = Action(kind="tool", name="delete", args={"side_effect": "irreversible"})
    assert policy.check(action) == "deny"


def test_plan_hash_binds_payload_and_tampering_pauses_execution(tmp_path):
    store = ApprovalStore(Journal(tmp_path / "journal.jsonl"))
    plan = Plan("daily review", (PlanStep("read", "read", 0.0), PlanStep("send", "external", 1.0)), "summary")
    approval = store.create(plan)
    assert approval.plan_hash == plan.hash
    assert store.approve(approval.approval_id, plan.hash)
    tampered = Plan(plan.goal, (plan.steps[0], PlanStep("changed", "external", 1.0)), plan.diff_summary)
    with pytest.raises(PermissionError, match="plan hash"):
        store.require_approved(tampered)


def test_capability_grant_only_decays_for_child_and_unattended_external_is_denied(tmp_path):
    grant = CapabilityGrant("g1", "user", "agent", ("calendar",), Effect.external,
                            ("https://example.invalid",), 2.0,
                            datetime.now(UTC) + timedelta(hours=1), True)
    child = grant.decay(scope=("calendar",), effect_ceiling=Effect.write, egress_allowlist=())
    assert child.effect_ceiling is Effect.write and child.egress_allowlist == ()
    with pytest.raises(PermissionError, match="unattended"):
        grant.check("calendar", Effect.external, "https://example.invalid", unattended=True)
    assert grant.check("calendar", Effect.write) is True


def test_rule_of_two_requires_all_three_legs_or_declared_mitigations():
    rule = RuleOfTwo()
    with pytest.raises(PermissionError, match="Rule of Two"):
        rule.check(private_data=True, untrusted_content=True, external_egress=True)
    assert rule.check(private_data=True, untrusted_content=True, external_egress=True,
                      mitigations={"data_labels", "egress_allowlist", "approval_node"}) is True
    spec = WorkflowSpec(name="x", state={"x": StateField(type="any")},
                        nodes=[NodeBase(id="a", type="rule", writes=["x"])], entry="a")
    assert rule.validate_spec(spec, private_data=True, untrusted_content=True, external_egress=True,
                             mitigations={"data_labels", "egress_allowlist", "approval_node"})


def test_dual_budget_hard_stops_money_reach_approval_and_digest():
    budget = DualBudget(5.0, 3, 3, 3)
    budget.reserve(money=4.0, reach=1, approvals=1, digest_items=2)
    with pytest.raises(BudgetExceeded):
        budget.reserve(money=1.01)
    with pytest.raises(BudgetExceeded):
        budget.reserve(reach=3)
    with pytest.raises(BudgetExceeded):
        budget.reserve(approvals=3)
    with pytest.raises(BudgetExceeded):
        budget.reserve(digest_items=2)
    assert budget.snapshot()["money"] == 4.0


def test_kill_switch_blocks_write_and_recovers_explicitly(tmp_path):
    journal = Journal(tmp_path / "journal.jsonl")
    switch = KillSwitch(tmp_path / "STOP", journal)
    switch.stop()
    with pytest.raises(PermissionError, match="kill switch"):
        switch.require(Effect.write)
    assert any(r["kind"] == "kill_switch" for r in journal.records())
    switch.resume()
    assert switch.require(Effect.write) is True


def test_cli_facing_journal_records_approval_and_budget(tmp_path):
    journal = Journal(tmp_path / "journal.jsonl")
    store = ApprovalStore(journal)
    plan = Plan("read", (PlanStep("read file", "read", 0),), "none")
    approval = store.create(plan)
    store.approve(approval.approval_id, plan.hash)
    assert store.require_approved(plan).approval_id == approval.approval_id
    assert journal.verify()

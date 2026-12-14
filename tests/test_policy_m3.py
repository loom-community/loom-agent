from datetime import UTC, datetime, timedelta

import pytest
from loom.core.tools import tool
from loom.core.types import Action

from loom_agent.journal import Journal
from loom_agent.policy_ext import (
    CapabilityGrant,
    Effect,
    GrantStore,
    RuleOfTwo,
    check_effect,
    configure_tool,
    effect_policy,
)


def test_effect_approval_and_irreversible_always_allow():
    with pytest.raises(PermissionError):
        check_effect(Effect.write)
    assert check_effect(Effect.write, approved=True)
    with pytest.raises(PermissionError):
        check_effect(Effect.irreversible, always_allow=True)
    assert check_effect(Effect.irreversible, approved=True)
    policy = effect_policy(Effect.irreversible, always_allow=True)
    action = Action(kind="tool", name="delete", args={"side_effect": "irreversible"})
    assert policy.check(action) == "deny"
    policy.approve(action)
    assert policy.check(action) == "allow"


def test_configure_tool_sets_real_requires_approval():
    @tool(side_effect="read")
    def write_file(path: str):
        return path

    configured = configure_tool(write_file, Effect.write)
    assert configured.requires_approval is True
    assert configured.side_effect == "write"
    assert configured.schema
    assert configure_tool(configured, Effect.read).requires_approval is False


def test_grant_store_persists_use_cost_and_revoke(tmp_path):
    journal = Journal(tmp_path / "journal.jsonl")
    store = GrantStore(journal)
    grant = CapabilityGrant("g1", "user", "agent", ("calendar",), Effect.write, (), 2.0,
                            datetime.now(UTC) + timedelta(hours=1))
    store.issue(grant)
    assert store.use("g1", principal="user", actor="agent", capability="calendar",
                     effect=Effect.write, cost=1, unattended=False)
    assert store.get("g1").used_cost == 1
    with pytest.raises(PermissionError):
        store.use("g1", principal="user", actor="agent", capability="calendar",
                  effect=Effect.write, cost=2, unattended=False)
    store.revoke("g1")
    with pytest.raises(PermissionError):
        store.use("g1", principal="user", actor="agent", capability="calendar",
                  effect=Effect.write, unattended=False)
    assert journal.verify()


def test_rule_of_two_parses_markdown_links_and_images(tmp_path):
    rule = RuleOfTwo()
    safe = "Labels: private data, untrusted content. Approval required. [doc](https://safe.invalid/x)![](https://safe.invalid/i.png)"
    assert rule.check_markdown(safe, {"safe.invalid"})
    with pytest.raises(PermissionError):
        rule.check_markdown(safe.replace("safe.invalid", "evil.invalid"), {"safe.invalid"})
    with pytest.raises(PermissionError):
        rule.check_markdown("![secret](https://safe.invalid/a.png)", set())

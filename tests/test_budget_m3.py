import pytest

from loom_agent.budget_ext import BudgetExceeded, DualBudget
from loom_agent.config import Config
from loom_agent.journal import Journal
from loom_agent.kill_switch import KillSwitch


def test_from_config_snapshot_and_reserve_are_persisted(tmp_path):
    config = Config(data_dir=tmp_path, daily_budget_yuan=5.0,
                    daily_reach_limit=3, daily_approval_limit=3, digest_max_items=3)
    journal = Journal(tmp_path / "journal.jsonl")
    budget = DualBudget.from_config(config, journal)
    assert budget.snapshot() == {"money": 0.0, "reach": 0, "approvals": 0, "digest_items": 0}
    budget.reserve(money=1.25, reach=1, approvals=1, digest_items=2)
    assert DualBudget.from_config(config, journal).snapshot() == {
        "money": 1.25, "reach": 1, "approvals": 1, "digest_items": 2}


def test_failed_reserve_is_atomic_and_journalled(tmp_path):
    config = Config(data_dir=tmp_path, daily_budget_yuan=1.0,
                    daily_reach_limit=1, daily_approval_limit=1, digest_max_items=1)
    journal = Journal(tmp_path / "journal.jsonl")
    budget = DualBudget.from_config(config, journal)
    with pytest.raises(BudgetExceeded):
        budget.reserve(money=1.01, reach=1)
    assert budget.snapshot() == {"money": 0.0, "reach": 0, "approvals": 0, "digest_items": 0}
    records = list(journal.records())
    assert records[-1]["kind"] == "budget_exceeded"
    assert journal.verify()


@pytest.mark.parametrize("kwargs", [
    {"money": -1}, {"money": float("nan")}, {"money": float("inf")}, {"reach": -1},
])
def test_budget_rejects_non_finite_or_negative_reservations(tmp_path, kwargs):
    budget = DualBudget.from_config(Config(data_dir=tmp_path), Journal(tmp_path / "journal.jsonl"))
    with pytest.raises(ValueError):
        budget.reserve(**kwargs)


def test_config_limits_are_hard_capped_at_m3_ceiling(tmp_path):
    config = Config(data_dir=tmp_path, daily_budget_yuan=50, daily_reach_limit=30,
                    daily_approval_limit=30, digest_max_items=30)
    budget = DualBudget.from_config(config, Journal(tmp_path / "journal.jsonl"))
    assert budget.limits == {"money": 5.0, "reach": 3, "approvals": 3, "digest_items": 3}


@pytest.mark.parametrize("field", ["daily_budget_yuan", "daily_reach_limit",
                                    "daily_approval_limit", "digest_max_items"])
def test_non_finite_config_limit_is_rejected(tmp_path, field):
    values = {field: float("nan")}
    config = Config(data_dir=tmp_path, **values)
    with pytest.raises(ValueError, match="finite"):
        DualBudget.from_config(config, Journal(tmp_path / "journal.jsonl"))


def test_new_budget_instance_shares_same_day_hard_limit(tmp_path):
    config = Config(data_dir=tmp_path, daily_budget_yuan=2.0,
                    daily_reach_limit=2, daily_approval_limit=2, digest_max_items=2)
    journal = Journal(tmp_path / "journal.jsonl")
    DualBudget.from_config(config, journal).reserve(money=1.5)
    with pytest.raises(BudgetExceeded):
        DualBudget.from_config(config, journal).reserve(money=0.51)


def test_kill_switch_uses_data_dir_stop_file_and_records_state(tmp_path):
    journal = Journal(tmp_path / "journal.jsonl")
    switch = KillSwitch(tmp_path, journal)
    assert switch.path == tmp_path / "STOP"
    switch.stop()
    assert switch.is_stopped()
    with pytest.raises(PermissionError, match="kill switch"):
        switch.require("write")
    switch.resume()
    assert not switch.is_stopped()
    assert switch.require("write") is True
    assert journal.verify()


def test_kill_switch_rejects_only_effects_that_can_write(tmp_path):
    switch = KillSwitch(tmp_path / "STOP", Journal(tmp_path / "journal.jsonl"))
    switch.stop()
    assert switch.require("read") is True
    assert switch.require("propose") is True
    with pytest.raises(PermissionError):
        switch.require("external")
    with pytest.raises(PermissionError):
        switch.require("irreversible")
    assert any(r["payload"].get("state") == "blocked" for r in switch.journal.records())


def test_kill_switch_does_not_follow_stop_symlink(tmp_path):
    outside = tmp_path / "outside"
    outside.write_text("sentinel")
    stop = tmp_path / "STOP"
    stop.symlink_to(outside)
    switch = KillSwitch(stop, Journal(tmp_path / "journal.jsonl"))
    with pytest.raises(PermissionError, match="symlink"):
        switch.stop()
    assert outside.read_text() == "sentinel"

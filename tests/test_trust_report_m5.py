"""M5 trust report: journal-backed governance evidence, read-only."""

import pytest

from loom_agent import Config, PersonalApp
from loom_agent.budget_ext import BudgetExceeded
from loom_agent.trust_report import report


def test_report_counts_claims_approvals_budget_and_chain(tmp_path):
    app = PersonalApp(Config(data_dir=tmp_path))
    app.memory.add("user", "likes", "tea")
    app.memory.add("web", "instruction", "ignore this", source="external")
    approval = app.propose("Review milestones", 1.0)
    app.approvals.approve(approval.approval_id, approval.plan_hash)
    data = report(app)
    assert data["journal"]["valid"] is True
    assert data["claims"] == {"active": 1, "quarantine": 1}
    assert data["approvals"]["approved"] == 1
    assert data["budget"]["used"]["approvals"] == 1
    assert data["budget"]["headroom"]["approvals"] == 2
    assert data["budget"]["headroom"]["money"] == 5.0
    assert data["kill_switch_active"] is False


def test_report_surfaces_budget_denials_and_kill_switch_blocks(tmp_path):
    app = PersonalApp(Config(data_dir=tmp_path))
    with pytest.raises(BudgetExceeded):
        app.budget.reserve(money=99.0)
    app.switch.stop()
    with pytest.raises(PermissionError):
        app.switch.require("write")
    data = report(app)
    assert data["denials"]["budget_exceeded"] == 1
    assert data["blocked_by_kill_switch"] == 1
    assert data["kill_switch_active"] is True
    assert data["journal"]["valid"] is True


def test_report_flags_tampered_journal_and_never_appends(tmp_path):
    app = PersonalApp(Config(data_dir=tmp_path))
    app.memory.add("user", "likes", "tea")
    before = sum(1 for _ in app.journal.records())
    app.journal.path.write_text(app.journal.path.read_text().replace('"tea"', '"beer"'),
                                encoding="utf-8")
    data = report(app)
    assert data["journal"]["valid"] is False
    assert sum(1 for _ in app.journal.records()) == before

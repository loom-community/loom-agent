import pytest

from loom_agent import Config, PersonalApp
from loom_agent.p6 import ProactiveMeter


def test_approved_then_expired_is_denied_at_all_three_entries(tmp_path):
    app = PersonalApp(Config(data_dir=tmp_path))
    approval = app.propose("notify", 0)
    app.approvals.approve(approval.approval_id, approval.plan_hash)
    app.approvals.expire(approval.approval_id)
    meter = ProactiveMeter(app.journal, app.budget, app.switch, app.approvals)

    with pytest.raises(PermissionError, match="expired"):
        app.approvals.require_approved(approval.plan, approval.approval_id)
    with pytest.raises(PermissionError, match="expired"):
        app.approvals.transition(approval.approval_id, "executing")
    with pytest.raises(PermissionError, match="expired"):
        meter.reserve_reach(approval_id=approval.approval_id)

    denied = [r for r in app.journal.records() if r["kind"] == "approval_expired_denied"]
    assert {r["payload"]["entry"] for r in denied} >= {"require_approved", "transition"}
    assert any(r["kind"] == "proactive_suppressed" for r in app.journal.records())

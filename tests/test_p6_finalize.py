
import pytest

from loom_agent import Config, PersonalApp
from loom_agent.p6 import ProactiveMeter, card_from_approval


def test_card_uses_real_approval_expiry_and_expired_cannot_approve(tmp_path):
    app = PersonalApp(Config(data_dir=tmp_path))
    approval = app.propose("notify", 0)
    # approval data is durable; expiry is bound to its creation timestamp, not render time
    card = card_from_approval(approval, app.budget, app.switch)
    assert card.expires_at == approval.expires_at
    assert card.expires_at
    app.approvals.expire(approval.approval_id)
    with pytest.raises(PermissionError, match="expired"):
        app.approvals.approve(approval.approval_id, approval.plan_hash)


def test_reach_requires_existing_approved_plan(tmp_path):
    app = PersonalApp(Config(data_dir=tmp_path))
    meter = ProactiveMeter(app.journal, app.budget, app.switch, app.approvals)
    with pytest.raises(PermissionError, match="approved"):
        meter.reserve_reach(approval_id="missing")
    approval = app.propose("notify", 0)
    with pytest.raises(PermissionError, match="approved"):
        meter.reserve_reach(approval_id=approval.approval_id)
    app.approvals.approve(approval.approval_id, approval.plan_hash)
    assert meter.reserve_reach(approval_id=approval.approval_id)

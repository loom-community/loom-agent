from pathlib import Path

ROOT = Path(__file__).parents[1]


def test_webui_event_supplies_mobile_state_fields():
    text = (ROOT / "clients/loom-agent/nanomuse/server/webui.py").read_text()
    for field in ("plan_hash", "expires_at", "effect_tier", "money_remaining", "reach_remaining", "kill_switch"):
        assert field in text


def test_api_has_hash_checked_fetch_and_rereview_routes():
    text = (ROOT / "clients/loom-agent/nanomuse/server/api.py").read_text()
    assert '"/api/approvals/{approval_id}"' in text
    assert '"/api/approvals/{approval_id}/re-review"' in text
    assert "approval_hash_mismatch_denied" in text
    assert "new plan_hash required" in text

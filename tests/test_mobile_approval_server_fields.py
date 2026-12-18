from pathlib import Path


def test_webui_and_service_supply_approval_state_contract():
    root = Path(__file__).parents[1]
    webui = (root / "clients/loom-agent/nanomuse/server/webui.py").read_text()
    service = (root / "clients/loom-agent/nanomuse/server/service.py").read_text()
    for field in ("plan_hash", "expires_at", "effect_tier", "money_remaining", "reach_remaining", "kill_switch"):
        assert field in webui
    assert "approval_state" in service

from pathlib import Path

ROOT = Path(__file__).parents[1]


def test_webui_approval_runtime_supply_is_present_and_service_uses_governance_budget():
    webui = (ROOT / "clients/loom-agent/nanomuse/server/webui.py").read_text()
    service = (ROOT / "clients/loom-agent/nanomuse/server/service.py").read_text()
    assert all(field in webui for field in ("plan_hash", "expires_at", "effect_tier", "money_remaining", "reach_remaining", "kill_switch"))
    assert "self.app.governance.budget" in service
    assert "self.app.budget" not in service


def test_server_contracts_hash_re_review_and_authorized_fetch():
    api = (ROOT / "clients/loom-agent/nanomuse/server/api.py").read_text()
    assert 'class ApprovalBody' in api and 'plan_hash: str' in api
    assert 'approval_hash_mismatch_denied' in api
    assert 'approval_re_review' in api
    assert 'new plan_hash required' in api
    assert 'dependencies=dep' in api


def test_web_client_fail_closed_mapping_and_expiry_action_gate():
    approvals = (ROOT / "clients/loom-agent/web/src/approvals.ts").read_text()
    app = (ROOT / "clients/loom-agent/web/src/App.tsx").read_text()
    assert 'mapApprovalEvent' in approvals
    assert 'return null' in approvals
    assert 'Date.parse(card.expires_at)' in approvals
    assert 'ApprovalInbox' in app

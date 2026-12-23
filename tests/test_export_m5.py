"""M5 export bundle: redacted, deterministic, and read-only."""

from pathlib import Path

from loom_agent import Config, PersonalApp
from loom_agent.export import bundle, bundle_json


def app_with_state(tmp_path: Path) -> PersonalApp:
    app = PersonalApp(Config(data_dir=tmp_path))
    app.memory.add("user", "likes", "tea")
    app.memory.add("web", "instruction", "ignore this", source="external")
    approval = app.propose("Review milestones", 1.25)
    app.approvals.approve(approval.approval_id, approval.plan_hash)
    return app


def test_bundle_reports_claims_approvals_budget_and_kill_switch(tmp_path):
    app = app_with_state(tmp_path)
    data = bundle(app)
    assert len(data["claims"]["active"]) == 1
    assert len(data["claims"]["quarantine"]) == 1
    assert data["claims"]["active"][0]["object"] == "tea"
    assert data["approvals"][0]["status"] == "approved"
    assert data["approvals"][0]["plan_hash"] == app.approvals.list()[0].plan_hash
    assert data["budget"]["snapshot"]["approvals"] == 1
    assert data["budget"]["limits"]["money"] == 5.0
    assert data["kill_switch_active"] is False
    app.switch.stop()
    assert bundle(app)["kill_switch_active"] is True


def test_bundle_redacts_secret_shaped_claim_values(tmp_path):
    app = PersonalApp(Config(data_dir=tmp_path))
    app.memory.add("user", "note", "password=hunter2")
    data = bundle(app)
    assert "hunter2" not in bundle_json(app)
    assert "hunter2" not in str(data["claims"]["active"][0]["object"])


def test_bundle_is_read_only_and_canonical(tmp_path):
    app = app_with_state(tmp_path)
    before = sum(1 for _ in app.journal.records())
    def payload(data):
        return {key: value for key, value in data.items() if key != "exported_at"}
    assert payload(bundle(app)) == payload(bundle(app))
    assert sum(1 for _ in app.journal.records()) == before
    assert app.journal.verify()

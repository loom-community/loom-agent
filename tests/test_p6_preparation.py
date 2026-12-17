from loom_agent import Config, PersonalApp
from loom_agent.p6 import ProactiveMeter, card_from_approval


def test_card_binds_hash_effect_and_visible_budget_stop(tmp_path):
    app = PersonalApp(Config(data_dir=tmp_path))
    approval = app.propose("write file", 1.0)
    card = card_from_approval(approval, app.budget, app.switch)
    assert card.plan_hash == approval.plan_hash and card.effect == "propose"
    assert "kill_switch" in card.render_html() and "money" in card.render_html()


def test_unapproved_write_never_runs_and_reach_budget_suppresses(tmp_path):
    app = PersonalApp(Config(data_dir=tmp_path))
    approval = app.propose("notify", 0)
    meter = ProactiveMeter(app.journal, app.budget, app.switch)
    app.budget.reserve(reach=3)
    with __import__("pytest").raises(PermissionError, match="approved"):
        meter.reserve_reach(approval_id=approval.approval_id)
    assert not any(r["kind"] == "proactive_reach" for r in app.journal.records())


def test_feedback_is_journaled(tmp_path):
    app = PersonalApp(Config(data_dir=tmp_path))
    meter = ProactiveMeter(app.journal, app.budget, app.switch)
    meter.record_feedback(useful=True, intrusive=False, reason="relevant")
    assert any(r["kind"] == "proactive_feedback" for r in app.journal.records())

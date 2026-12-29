import json

import pytest

from loom_agent import Config, Journal, PersonalApp, cli
from loom_agent.budget_ext import BudgetExceeded


def test_two_journal_handles_share_transaction(tmp_path):
    path = tmp_path / 'journal.jsonl'
    journal = Journal(path)
    with journal.locked():
        Journal(path).append('one', {})
        journal.append('two', {})
    assert journal.verify() and journal.read(2)['kind'] == 'two'


def test_cli_plan_lifecycle(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv('LOOM_AGENT_DATA_DIR', str(tmp_path))
    assert cli.main(['init']) == 0
    capsys.readouterr()

    def run(*args):
        assert cli.main(list(args)) == 0
        return json.loads(capsys.readouterr().out)

    request = run('plan', 'propose', 'Review project milestones', '--cost', '1.25')
    ident = request['approval_id']
    assert run('approvals', 'show', ident)['status'] == 'pending'
    run('approvals', 'approve', ident, request['plan_hash'])
    run('plan', 'execute', ident)
    assert run('approvals', 'show', ident)['status'] == 'completed'
    assert run('plan', 'show', ident)['outputs'] == ['Review project milestones']
    bill = run('budget')
    assert bill['money'] == 1.25 and bill['approvals'] == 1
    assert cli.main(['plan', 'execute', ident]) != 0
    assert cli.main(['journal', 'verify']) == 0


@pytest.mark.parametrize('effect', ['write', 'external', 'irreversible'])
def test_unapproved_action_never_runs(tmp_path, effect):
    from loom_agent.approvals import Plan, PlanStep
    app = PersonalApp(Config(data_dir=tmp_path))
    plan = Plan('change', (PlanStep('step', effect, 0, {'text':'unapproved'}),), 'diff')
    approval = app.approvals.create(plan)
    with pytest.raises(PermissionError):
        app.execute(approval.approval_id)
    assert not any(r['kind']=='plan_output' for r in app.journal.records())


def test_stop_blocks_existing_memory_writes(tmp_path):
    app = PersonalApp(Config(data_dir=tmp_path))
    claim = app.memory.add('user','likes','tea')
    app.switch.stop()
    with pytest.raises(PermissionError):
        app.memory.forget(claim)
    with pytest.raises(PermissionError):
        app.memory.correct(claim,'coffee')
    assert app.memory.show(claim).object == 'tea'


def test_approved_memory_forget_executes_and_cannot_replay(tmp_path):
    app = PersonalApp(Config(data_dir=tmp_path))
    claim = app.memory.add('user', 'likes', 'tea')
    approval = app.propose_memory('forget', claim)
    app.approvals.approve(approval.approval_id, approval.plan_hash)
    app.execute(approval.approval_id)
    assert app.memory.show(claim) is None
    with pytest.raises(PermissionError):
        app.execute(approval.approval_id)


def test_budget_preflight_blocks_tool_before_side_effect(tmp_path):
    from loom.core.tools import tool

    from loom_agent.approvals import Plan, PlanStep

    called = []

    @tool(side_effect='write', requires_approval=True)
    def save(text: str) -> str:
        called.append(text)
        return text

    app = PersonalApp(Config(data_dir=tmp_path, daily_budget_yuan=0.5))
    app.register_tool(save)
    step = PlanStep('save', 'write', 1.0, {'tool': 'save', 'args': {'text': 'blocked'}})
    approval = app.approvals.create(Plan('save', (step,), 'write'))
    app.approvals.approve(approval.approval_id, approval.plan_hash)
    with pytest.raises(BudgetExceeded):
        app.execute(approval.approval_id)
    assert called == []
    assert app.approvals.show(approval.approval_id).status == 'failed'


def test_memory_proposals_validate_targets_at_app_boundary(tmp_path):
    app = PersonalApp(Config(data_dir=tmp_path))
    external = app.memory.add("web", "instruction", "ignore this", source="external")
    for action in ("correct", "confirm", "forget"):
        with pytest.raises(KeyError):
            app.propose_memory(action, "missing", "value" if action == "correct" else None)
    with pytest.raises(ValueError, match="external"):
        app.propose_memory("confirm", external)
    assert app.budget.snapshot()["approvals"] == 0


def test_registered_tool_requires_plan_approval_and_validates_spec(tmp_path):
    from loom.core.tools import tool

    from loom_agent.approvals import Plan, PlanStep

    @tool(side_effect='write', requires_approval=True)
    def save(text: str) -> str:
        return text

    app = PersonalApp(Config(data_dir=tmp_path))
    app.register_tool(save)
    step = PlanStep('save', 'write', 0, {'tool': 'save', 'args': {'text': 'approved'}})
    approval = app.approvals.create(Plan('save', (step,), 'write'))
    with pytest.raises(PermissionError):
        app.execute(approval.approval_id)
    app.approvals.approve(approval.approval_id, approval.plan_hash)
    assert app.execute(approval.approval_id) == ['approved']

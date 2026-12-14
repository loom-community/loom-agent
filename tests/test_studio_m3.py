import pytest

from loom_agent.approvals import ApprovalStore, Plan, PlanStep
from loom_agent.journal import Journal
from loom_agent.studio import render_inbox


def test_render_empty_inbox(tmp_path):
    path = tmp_path / 'journal.jsonl'
    html = render_inbox(ApprovalStore(Journal(path)))
    assert 'No approval plans.' in html and not path.exists()


@pytest.mark.parametrize('decision,status', [('approve', 'approved'), ('reject', 'rejected')])
def test_render_shared_journal_receipt(tmp_path, decision, status):
    journal = Journal(tmp_path / 'journal.jsonl')
    writer = ApprovalStore(journal)
    plan = Plan('<goal>', (PlanStep('Review material', 'write', 1.5,
                                     {'value': '<img src=x>'}),), '<script>x</script>')
    receipt = writer.create(plan)
    html = render_inbox(ApprovalStore(journal))
    assert f'loom-agent approvals approve {receipt.approval_id} {plan.hash}' in html
    assert f'loom-agent approvals reject {receipt.approval_id}' in html
    for expected in ('pending', '&lt;goal&gt;', 'Review material', 'write', '¥1.5',
                     '&lt;img src=x&gt;', '&lt;script&gt;x&lt;/script&gt;'):
        assert expected in html
    assert '<script' not in html and '<img' not in html and '<form' not in html
    if decision == 'approve':
        writer.approve(receipt.approval_id, plan.hash)
    else:
        writer.reject(receipt.approval_id)
    before = journal.path.read_bytes()
    html = render_inbox(ApprovalStore(Journal(journal.path)))
    assert f'<dd>{status}</dd>' in html and plan.hash in html
    assert 'loom-agent approvals approve ' not in html
    assert journal.path.read_bytes() == before and journal.verify()

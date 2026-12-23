import asyncio

import pytest

nanomuse = pytest.importorskip("nanomuse")
from nanomuse.schema import RiskLevel
from nanomuse.server.events import EventBus, Timeline
from nanomuse.server.webui import WebUI
from nanomuse.ui import ApprovalRequest


@pytest.mark.asyncio
async def test_rereview_timeout_resolves_and_cleans_new_pending(tmp_path):
    timeline = Timeline('main', tmp_path/'timeline.json')
    ui = WebUI(EventBus(), lambda _: timeline, approval_timeout=.02)
    ui._timelines_provider=lambda:[('main',timeline)]
    task=asyncio.create_task(ui.ask_approval(ApprovalRequest(tool='x',args={},summary='x',risk=RiskLevel.MODERATE)))
    await asyncio.sleep(0)
    old=next(e for e in timeline.events if e.get('type')=='approval')
    fresh=ui.re_review_approval(old['id'],'new')
    assert fresh and fresh['id'] in ui.pending_approvals
    await asyncio.sleep(.04)
    assert fresh['id'] not in ui.pending_approvals
    assert (await task).approved is False

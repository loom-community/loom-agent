import asyncio

import pytest

nanomuse = pytest.importorskip("nanomuse")
from nanomuse.schema import RiskLevel
from nanomuse.server.events import EventBus, Timeline
from nanomuse.server.webui import WebUI
from nanomuse.ui import ApprovalRequest


@pytest.mark.asyncio
async def test_rereview_bridges_new_card_to_original_wait_and_refreshes_expiry(tmp_path):
    timeline = Timeline("main", tmp_path / "timeline.json")
    ui = WebUI(EventBus(), lambda _thread: timeline, approval_timeout=60,
               approval_state=lambda: {"money_remaining": 4, "reach_remaining": 2, "kill_switch": False})
    ui._timelines_provider = lambda: [("main", timeline)]
    waiting = asyncio.create_task(ui.ask_approval(ApprovalRequest(tool="sender", args={}, summary="Send", risk=RiskLevel.MODERATE)))
    await asyncio.sleep(0)
    old = next(event for event in timeline.events if event.get("type") == "approval")
    fresh = ui.re_review_approval(old["id"], "new-hash")
    assert fresh and fresh["status"] == "pending" and fresh["plan_hash"] == "new-hash"
    assert fresh["expires_at"] == old["expires_at"]
    assert old["id"] not in ui.pending_approvals
    assert ui.resolve_approval(fresh["id"], True)
    assert (await waiting).approved is True

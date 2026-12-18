import asyncio

import pytest

nanomuse = pytest.importorskip("nanomuse")
from nanomuse.schema import RiskLevel
from nanomuse.server.events import EventBus, Timeline
from nanomuse.server.webui import WebUI
from nanomuse.ui import ApprovalRequest


@pytest.mark.asyncio
async def test_ask_approval_emits_real_fields_and_resolves(tmp_path):
    timeline = Timeline("main", tmp_path / "timeline.json")
    ui = WebUI(EventBus(), lambda _thread: timeline, approval_timeout=30,
               approval_state=lambda: {"money_remaining": 4, "reach_remaining": 2, "kill_switch": False})
    task = asyncio.create_task(ui.ask_approval(ApprovalRequest(tool="sender", args={"to": "x"},
        summary="Send message", risk=RiskLevel.MODERATE)))
    await asyncio.sleep(0)
    event = next(e for e in timeline.events if e.get("type") == "approval")
    assert event["args"]["plan_hash"] and event["args"]["expires_at"]
    assert event["args"]["money_remaining"] == 4
    assert event["args"]["reach_remaining"] == 2
    assert ui.resolve_approval(event["id"], True)
    assert (await task).approved is True


@pytest.mark.asyncio
async def test_ask_approval_timeout_denies_and_cleans_pending(tmp_path):
    timeline = Timeline("main", tmp_path / "timeline.json")
    ui = WebUI(EventBus(), lambda _thread: timeline, approval_timeout=0.01)
    decision = await ui.ask_approval(ApprovalRequest(tool="sender", args={}, summary="Send", risk=RiskLevel.MODERATE))
    assert decision.approved is False
    assert ui.pending_approvals == {}
    event = next(event for event in timeline.events if event.get("type") == "approval")
    assert event["status"] == "expired"

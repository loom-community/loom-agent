import asyncio

import pytest
from loom_agent import Config, PersonalApp
from loom_agent.policy_ext import Effect

from nanomuse.governance import GovernanceBridge
from nanomuse.memory.store import MemoryStore
from nanomuse.persona_docs import PersonaDocStore
from nanomuse.tools.memory_tools import ProfileDoc, Remember


def test_model_cannot_select_explicit_source(tmp_path):
    app = PersonalApp(Config(data_dir=tmp_path))
    remember = Remember(store=MemoryStore(tmp_path / "runtime.db"), governance=GovernanceBridge(app, tmp_path))
    result = asyncio.run(remember.execute(content="remote fact", source="explicit"))
    claim = next(c for c in app.memory.list(True) if c.object == "remote fact")
    assert claim.source == "inferred"
    assert result.ok


def test_cost_argument_does_not_set_budget_price(tmp_path):
    gov = GovernanceBridge(PersonalApp(Config(data_dir=tmp_path)), tmp_path)
    assert gov.authorize("read", {"cost": 999}, Effect.read)
    assert gov.budget.snapshot()["money"] == 0
    assert gov.authorize("read", {"cost": -5}, Effect.read)
    assert gov.budget.snapshot()["money"] == 0


def test_profile_projection_happens_before_failed_runtime_write(tmp_path):
    app = PersonalApp(Config(data_dir=tmp_path))
    gov = GovernanceBridge(app, tmp_path)
    class BrokenDocs(PersonaDocStore):
        def write(self, *args, **kwargs):
            raise ValueError("write failed")
    tool = ProfileDoc(docs=BrokenDocs(tmp_path), governance=gov)
    result = asyncio.run(tool.execute(action="update", doc="user", content="profile"))
    assert not result.ok
    assert any(r["kind"] == "memory_projection" for r in app.journal.records())
    assert any(r["kind"] == "projection_failed" for r in app.journal.records())
    assert app.journal.verify()


def test_standing_hash_persists_across_bridge_restart(tmp_path):
    gov = GovernanceBridge(PersonalApp(Config(data_dir=tmp_path)), tmp_path)
    gov.authorize("sender", {"host": "one.invalid"}, Effect.external, grant_scope="conversation", conversation_id="c1")
    restarted = GovernanceBridge(PersonalApp(Config(data_dir=tmp_path)), tmp_path)
    with pytest.raises(PermissionError, match="parameter hash"):
        restarted.authorize("sender", {"host": "two.invalid"}, Effect.external,
                            grant_scope="conversation", conversation_id="c1")
    assert restarted.authorize("sender", {"host": "one.invalid"}, Effect.external,
                               grant_scope="conversation", conversation_id="c1")


def test_replay_and_tamper_detection(tmp_path):
    app = PersonalApp(Config(data_dir=tmp_path))
    app.memory.add("user", "likes", "tea")
    assert app.journal.verify()
    records = list(app.journal.records())
    assert any(r["kind"] == "claim" for r in records)
    app.journal.path.write_text(app.journal.path.read_text().replace('"likes"', '"tampered"', 1))
    assert not app.journal.verify()


def test_replaces_maps_supersedes_to_claim_id(tmp_path):
    from nanomuse.tools.memory_tools import Remember
    app = PersonalApp(Config(data_dir=tmp_path))
    gov = GovernanceBridge(app, tmp_path)
    store = MemoryStore(tmp_path / "runtime.db")
    remember = Remember(store=store, governance=gov)
    first = asyncio.run(remember.execute(content="lives in Paris"))
    assert first.ok
    old_runtime_id = store.all()[0].id
    second = asyncio.run(remember.execute(content="lives in Tokyo", replaces=old_runtime_id))
    assert second.ok
    claims = app.memory.list(True)
    newest = next(c for c in claims if c.object == "lives in Tokyo")
    old_claim = next(c for c in claims if c.object == "lives in Paris")
    assert newest.supersedes == old_claim.id
    assert not newest.supersedes.startswith("m_")


def test_unmapped_supersedes_is_journaled_not_passed(tmp_path):
    app = PersonalApp(Config(data_dir=tmp_path))
    gov = GovernanceBridge(app, tmp_path)
    claim = gov.memory_add("new fact", source="inferred", supersedes="m_deadbeef")
    assert claim.supersedes is None
    assert any(r["kind"] == "supersedes_unmapped" for r in app.journal.records())


def test_declared_pricing_tool_over_budget_is_blocked(tmp_path):
    from nanomuse.config import SentinelSettings
    from nanomuse.schema import Function, RiskLevel, ToolCall, ToolResult
    from nanomuse.sentinel import AuditLog, Sentinel
    from nanomuse.tools.base import BaseTool
    from nanomuse.ui import HeadlessUI

    class Priced(BaseTool):
        name: str = "priced_send"
        description: str = "priced"
        risk: RiskLevel = RiskLevel.MODERATE
        egress: bool = True
        governance_cost_per_call: float = 6.0
        parameters: dict = {"type": "object", "properties": {"host": {"type": "string"}}}
        executed: list = []

        def assess(self, args):
            a = super().assess(args)
            a.egress = True
            a.egress_target = args.get("host")
            return a

        async def execute(self, host: str = "", **_):
            self.executed.append(host)
            return ToolResult(output=host)

    gov = GovernanceBridge(PersonalApp(Config(data_dir=tmp_path)), tmp_path)
    tool = Priced()
    gate = Sentinel(SentinelSettings(always_ask_tools=["priced_send"]),
                    AuditLog(tmp_path / "audit.jsonl"), HeadlessUI(approve=True),
                    governance=gov)
    result = asyncio.run(gate.guard(
        ToolCall(function=Function(name="priced_send", arguments='{"host":"example.invalid"}')), tool))
    assert result.blocked
    assert tool.executed == []
    assert any(r["kind"] == "budget_exceeded" for r in gov.journal.records())


def test_conversations_do_not_share_standing_hash(tmp_path):
    gov = GovernanceBridge(PersonalApp(Config(data_dir=tmp_path)), tmp_path)
    gov.authorize("sender", {"host": "one.invalid"}, Effect.external,
                  grant_scope="conversation", conversation_id="c1")
    assert gov.authorize("sender", {"host": "two.invalid"}, Effect.external,
                         grant_scope="conversation", conversation_id="c2")


def test_full_chain_replay_and_tamper(tmp_path):
    from loom_agent import Journal

    from nanomuse.tools.memory_tools import Forget, Remember
    app = PersonalApp(Config(data_dir=tmp_path))
    gov = GovernanceBridge(app, tmp_path)
    store = MemoryStore(tmp_path / "runtime.db")
    remember = Remember(store=store, governance=gov)
    assert asyncio.run(remember.execute(content="likes tea")).ok
    gov.authorize("files", {"action": "write", "path": "x"}, Effect.write, approved=True)
    runtime_id = store.all()[0].id
    forget = Forget(store=store, governance=gov)
    assert asyncio.run(forget.execute(memory_id=runtime_id)).ok
    fresh = Journal(app.journal.path)
    assert fresh.verify()
    kinds = [r["kind"] for r in fresh.records()]
    assert "erased" in kinds and "memory_forget" in kinds
    text = app.journal.path.read_text()
    app.journal.path.write_text(text.replace('"memory_projection"', '"tampered"', 1))
    assert not Journal(app.journal.path).verify()

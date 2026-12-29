"""Erasure semantics and taint escalation for memory writes (review P1-6, P0-2 item 4)."""

import asyncio

from loom_agent import Config, PersonalApp

from nanomuse.config import SentinelSettings
from nanomuse.governance import GovernanceBridge
from nanomuse.memory.store import MemoryStore
from nanomuse.sentinel.policy import Decision, Policy
from nanomuse.tools.base import CallAssessment
from nanomuse.tools.memory_tools import Forget, Remember


def bridge(tmp_path):
    return GovernanceBridge(PersonalApp(Config(data_dir=tmp_path)), tmp_path)


def remembered(store, governance=None, content="the landlord is Bob Li"):
    tool = Remember(store=store, governance=governance)
    assert asyncio.run(tool.execute(content=content)).ok
    return store.all()[0]


def test_governed_forget_leaves_no_restorable_copy(tmp_path):
    store = MemoryStore(tmp_path / "runtime.db")
    gov = bridge(tmp_path)
    item = remembered(store, gov)
    store.put_vectors("test-model", {item.id: ("hash", [0.1, 0.2])})
    forget = Forget(store=store, governance=gov)
    assert asyncio.run(forget.execute(memory_id=item.id)).ok
    change = store.history()[0]
    assert change.before == []
    assert store.restore(change.id) is not None
    assert store.get(item.id) is None
    assert store.vectors("test-model") == {}
    assert "Bob Li" not in (tmp_path / "runtime.db").read_bytes().decode("utf-8", "ignore")


def test_governed_query_forget_leaves_no_restorable_copy(tmp_path):
    store = MemoryStore(tmp_path / "runtime.db")
    gov = bridge(tmp_path)
    remembered(store, gov, "the landlord is Bob Li")
    remembered(store, gov, "Bob Li likes tea")
    forget = Forget(store=store, governance=gov)
    assert asyncio.run(forget.execute(query="Bob Li")).ok
    assert store.count() == 0
    assert all(change.before == [] for change in store.history())


def test_ungoverned_forget_stays_restorable(tmp_path):
    store = MemoryStore(tmp_path / "runtime.db")
    item = remembered(store)
    assert asyncio.run(Forget(store=store).execute(memory_id=item.id)).ok
    change = store.history()[0]
    assert [before.content for before in change.before] == [item.content]
    store.restore(change.id)
    assert store.get(item.id) is not None


def test_confirm_promotes_a_runtime_memory_by_its_runtime_id(tmp_path):
    store = MemoryStore(tmp_path / "runtime.db")
    gov = bridge(tmp_path)
    item = remembered(store, gov, "prefers window seats")
    claim = next(c for c in gov.memory.list(True) if c.object == "prefers window seats")
    assert claim.status == "quarantine"
    gov.memory_confirm(item.id)
    assert gov.memory.show(claim.id).status == "active"
    assert "prefers window seats" in gov.memory.profile.read_text()


def test_clear_is_logged_and_drops_vectors(tmp_path):
    store = MemoryStore(tmp_path / "runtime.db")
    item = remembered(store)
    store.put_vectors("test-model", {item.id: ("hash", [0.1, 0.2])})
    assert store.clear() == 1
    assert store.count() == 0
    assert store.vectors("test-model") == {}
    assert store.history()[0].action == "clear"


def test_tainted_memory_write_asks_even_in_auto_mode():
    policy = Policy(SentinelSettings(mode="auto"))
    assessment = CallAssessment(writes_memory=True, summary="remember: a fact")
    result = policy.evaluate("remember", {"content": "a fact"}, assessment, tainted=True)
    assert result.decision == Decision.ASK and result.tainted_ask
    calm = policy.evaluate("remember", {"content": "a fact"}, assessment, tainted=False)
    assert calm.decision == Decision.ALLOW


def test_remember_and_profile_update_are_memory_writes(tmp_path):
    from nanomuse.persona_docs import PersonaDocStore
    from nanomuse.tools.memory_tools import ProfileDoc, Recall

    store = MemoryStore(tmp_path / "runtime.db")
    assert Remember(store=store).assess({"content": "x"}).writes_memory
    tool = ProfileDoc(docs=PersonaDocStore(tmp_path))
    assert tool.assess({"action": "update", "doc": "user"}).writes_memory
    assert not tool.assess({"action": "read", "doc": "user"}).writes_memory
    assert not Recall(store=store).assess({"query": "x"}).writes_memory

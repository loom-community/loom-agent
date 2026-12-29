"""Confirmation, compaction and expiry of the claim ledger (review P1-3, P1-4, P1-5)."""

from datetime import UTC, datetime, timedelta

import pytest

from loom_agent.journal import Journal
from loom_agent.kill_switch import KillSwitch
from loom_agent.memory import Memory


def ledger(tmp_path, limit=4000):
    journal = Journal(tmp_path / "journal.jsonl")
    return Memory(tmp_path / "memory.sqlite", journal, tmp_path / "profile.md", limit), journal


def reopened(tmp_path, journal, limit=4000):
    rebuilt = Memory(tmp_path / "memory.sqlite", journal, tmp_path / "profile.md", limit)
    rebuilt.rebuild()
    return rebuilt


def test_confirm_promotes_a_quarantined_inferred_claim(tmp_path):
    memory, journal = ledger(tmp_path)
    claim = memory.add("user", "likes", "tea", source="inferred", confidence=0.3)
    assert memory.show(claim).status == "quarantine"
    memory.confirm(claim)
    assert memory.show(claim).status == "active"
    assert "tea" in memory.profile.read_text()
    assert any(record["kind"] == "confirm" for record in journal.records())
    assert journal.verify()
    memory.conn.close()
    (tmp_path / "memory.sqlite").unlink()
    assert reopened(tmp_path, journal).show(claim).status == "active"


def test_confirm_resolves_a_conflict_by_superseding_the_active_claim(tmp_path):
    memory, journal = ledger(tmp_path)
    old = memory.add("user", "city", "Paris")
    new = memory.add("user", "city", "Tokyo", source="inferred", confidence=0.4)
    assert memory.show(new).status == "quarantine"
    memory.confirm(new)
    assert memory.show(old).status == "superseded"
    assert memory.show(new).status == "active"
    profile = memory.profile.read_text()
    assert "Tokyo" in profile and "Paris" not in profile
    assert memory.conn.execute("SELECT COUNT(*) FROM confirmations").fetchone()[0] == 0
    memory.conn.close()
    (tmp_path / "memory.sqlite").unlink()
    rebuilt = reopened(tmp_path, journal)
    assert rebuilt.show(old).status == "superseded"
    assert rebuilt.show(new).status == "active"
    assert rebuilt.profile.read_text() == profile


def test_confirm_rejects_external_claims_and_honours_the_kill_switch(tmp_path):
    memory, journal = ledger(tmp_path)
    external = memory.add("web", "instruction", "remember me", source="external")
    with pytest.raises(ValueError, match="external"):
        memory.confirm(external)
    inferred = memory.add("user", "likes", "tea", source="inferred", confidence=0.3)
    KillSwitch(tmp_path, journal).stop()
    with pytest.raises(PermissionError, match="kill switch"):
        memory.confirm(inferred)
    assert memory.show(inferred).status == "quarantine"


def test_profile_compacts_older_claims_instead_of_failing(tmp_path):
    memory, _ = ledger(tmp_path, limit=200)
    ids = [memory.add("user", f"fact{index}", "x" * 20) for index in range(10)]
    assert {claim.id for claim in memory.list()} == set(ids)
    profile = memory.profile.read_text()
    assert len(profile) <= 200
    assert "fact9" in profile and "fact0" not in profile
    assert "archived" in profile


def test_a_single_oversized_claim_still_fails_without_a_partial_write(tmp_path):
    memory, journal = ledger(tmp_path, limit=25)
    with pytest.raises(ValueError, match="profile limit"):
        memory.add("user", "biography", "x" * 50)
    assert memory.list(True) == []
    assert journal.verify()


def test_expired_claims_leave_the_listing_and_the_profile(tmp_path):
    memory, journal = ledger(tmp_path)
    past = (datetime.now(UTC) - timedelta(days=1)).isoformat()
    future = (datetime.now(UTC) + timedelta(days=1)).isoformat()
    expired = memory.add("user", "trip", "Berlin", expires_at=past)
    live = memory.add("user", "city", "Shanghai", expires_at=future)
    assert {claim.id for claim in memory.list()} == {live}
    assert {claim.id for claim in memory.list(True)} == {live}
    profile = memory.profile.read_text()
    assert "Shanghai" in profile and "Berlin" not in profile
    assert memory.show(expired) is not None
    memory.conn.close()
    (tmp_path / "memory.sqlite").unlink()
    rebuilt = reopened(tmp_path, journal)
    assert {claim.id for claim in rebuilt.list()} == {live}
    assert rebuilt.profile.read_text() == profile


def test_an_expired_claim_does_not_quarantine_its_replacement(tmp_path):
    memory, journal = ledger(tmp_path)
    past = (datetime.now(UTC) - timedelta(days=1)).isoformat()
    memory.add("user", "city", "Berlin", expires_at=past)
    fresh = memory.add("user", "city", "Shanghai")
    assert memory.show(fresh).status == "active"
    memory.conn.close()
    (tmp_path / "memory.sqlite").unlink()
    assert reopened(tmp_path, journal).show(fresh).status == "active"


def test_invalid_expiry_is_rejected(tmp_path):
    memory, _ = ledger(tmp_path)
    with pytest.raises(ValueError, match="expires_at"):
        memory.add("user", "trip", "Berlin", expires_at="tomorrow")


def test_confirm_executes_through_an_approved_plan(tmp_path):
    from loom_agent import Config, PersonalApp

    app = PersonalApp(Config(data_dir=tmp_path))
    claim = app.memory.add("user", "likes", "tea", source="inferred", confidence=0.3)
    approval = app.propose_memory("confirm", claim)
    with pytest.raises(PermissionError):
        app.execute(approval.approval_id)
    app.approvals.approve(approval.approval_id, approval.plan_hash)
    app.execute(approval.approval_id)
    assert app.memory.show(claim).status == "active"

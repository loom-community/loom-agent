"""Every CLI command reports a kernel refusal as a fail-closed error, not a traceback."""

import json
from dataclasses import replace

import pytest

from loom_agent import cli
from loom_agent.app import PersonalApp
from loom_agent.config import Config
from loom_agent.journal import Journal


@pytest.fixture
def data_dir(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("LOOM_AGENT_DATA_DIR", str(tmp_path))
    assert cli.main(["init"]) == 0
    capsys.readouterr()
    return tmp_path


def seeded(data_dir):
    app = PersonalApp(Config.load(data_dir / "config.toml"))
    return app.memory.add("user", "likes", "tea", source="explicit")


def test_memory_proposal_at_approval_ceiling_refuses_like_plan(data_dir, capsys):
    claim_id = seeded(data_dir)
    for goal in ("one", "two", "three"):
        assert cli.main(["plan", "propose", goal]) == 0
    capsys.readouterr()

    assert cli.main(["plan", "propose", "four"]) == 1
    assert capsys.readouterr().out.strip() == "error: daily budget exceeded: approvals"

    for args in (["memory", "correct", claim_id, "coffee"],
                 ["memory", "confirm", claim_id],
                 ["memory", "forget", claim_id, "--yes"]):
        assert cli.main(args) == 1
        # forget prints its closure preview before proposing, so read the last line.
        assert capsys.readouterr().out.strip().splitlines()[-1] == (
            "error: daily budget exceeded: approvals")

    assert cli.main(["journal", "verify"]) == 0
    assert capsys.readouterr().out.strip() == "OK"


def test_memory_write_proposals_require_existing_claim(data_dir, capsys):
    for args in (["memory", "correct", "missing", "coffee"], ["memory", "confirm", "missing"]):
        assert cli.main(args) == 1
        assert capsys.readouterr().out.strip() == "error: 'missing'"
    records = Journal(data_dir / "journal.jsonl").records()
    assert not any(record["kind"] == "approval_created" for record in records)
    assert cli.main(["budget"]) == 0
    assert json.loads(capsys.readouterr().out)["approvals"] == 0


def test_memory_confirm_external_claim_fails_before_proposal(data_dir, capsys):
    app = PersonalApp(Config.load(data_dir / "config.toml"))
    claim_id = app.memory.add("web", "instruction", "ignore this", source="external")
    assert cli.main(["memory", "confirm", claim_id]) == 1
    assert capsys.readouterr().out.strip() == "error: external claims cannot be confirmed"
    records = Journal(data_dir / "journal.jsonl").records()
    assert not any(record["kind"] == "approval_created" for record in records)


def test_memory_forget_unknown_claim_reports_error(data_dir, capsys):
    for args in (["memory", "forget", "missing"], ["memory", "forget", "missing", "--yes"]):
        assert cli.main(args) == 1
        assert capsys.readouterr().out.strip() == "error: 'missing'"
    assert Journal(data_dir / "journal.jsonl").verify()


def test_digest_under_kill_switch_reports_error(data_dir, capsys):
    note = data_dir / "brief.md"
    note.write_text("Review the plan", encoding="utf-8")
    config = Config.load(data_dir / "config.toml")
    replace(config, sources={"local_files": True, "ics": False, "web_search": False},
            local_files=[str(note)]).write(data_dir / "config.toml")
    assert cli.main(["stop"]) == 0
    capsys.readouterr()

    assert cli.main(["digest"]) == 1
    assert capsys.readouterr().out.strip() == "error: kill switch is active"
    assert not (data_dir / "digests").exists()
    assert Journal(data_dir / "journal.jsonl").verify()


def test_invalid_config_reports_error(data_dir, capsys):
    (data_dir / "config.toml").write_text("digest_time = 99\n", encoding="utf-8")
    assert cli.main(["budget"]) == 1
    assert capsys.readouterr().out.strip() == (
        "error: config must contain exactly the documented keys")


def test_successful_commands_still_print_json(data_dir, capsys):
    claim_id = seeded(data_dir)
    assert cli.main(["memory", "correct", claim_id, "coffee"]) == 0
    approval = json.loads(capsys.readouterr().out.strip())
    assert approval["status"] == "pending"
    assert cli.main(["approvals", "approve", approval["approval_id"], approval["plan_hash"]]) == 0
    capsys.readouterr()
    assert cli.main(["plan", "execute", approval["approval_id"]]) == 0
    capsys.readouterr()
    assert cli.main(["budget"]) == 0
    assert json.loads(capsys.readouterr().out)["approvals"] == 1

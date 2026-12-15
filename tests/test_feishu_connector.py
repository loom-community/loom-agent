from pathlib import Path

import pytest

from loom_agent.connectors.feishu import FeishuConnector


def fake_cli(path: Path):
    path.write_text("""#!/usr/bin/env python3
import json, sys
payload = json.load(sys.stdin)
if payload['command'] == 'calendar.list':
 print(json.dumps({'events':[{'id':'e1','summary':'Team sync','start':'2026-12-20T09:00:00+08:00'}]}))
elif payload['command'] == 'tasks.list':
 print(json.dumps({'tasks':[{'id':'t1','title':'Ship digest','due':'2026-12-21'}]}))
elif payload['command'] == 'message.draft':
 print(json.dumps({'draft_id':'d1','text':payload['text']}))
else: raise SystemExit(2)
""")
    path.chmod(0o755)


def test_manifest_is_read_only_by_default_and_identity_isolated(tmp_path):
    cli = tmp_path / "lark-cli"
    fake_cli(cli)
    connector = FeishuConnector(cli, tmp_path / "journal.jsonl")
    assert connector.manifest().effect == "read"
    assert connector.manifest().enabled is False
    user = connector.list_calendar(as_user="alice")
    bot = connector.list_tasks(as_bot="digest-bot")
    assert user[0].citation.startswith("feishu:calendar:e1")
    assert bot[0].citation.startswith("feishu:tasks:t1")
    assert user[0].identity == "user:alice"
    assert bot[0].identity == "bot:digest-bot"
    assert connector.journal.verify()


def test_only_allowlisted_read_commands_are_invoked(tmp_path):
    cli = tmp_path / "lark-cli"
    fake_cli(cli)
    connector = FeishuConnector(cli, tmp_path / "journal.jsonl")
    connector.run_readonly("calendar.list", as_user="alice")
    with pytest.raises(PermissionError, match="read-only"):
        connector.run_readonly("message.send", as_user="alice")


def test_message_is_draft_plan_only_and_never_sent(tmp_path):
    cli = tmp_path / "lark-cli"
    fake_cli(cli)
    connector = FeishuConnector(cli, tmp_path / "journal.jsonl")
    draft = connector.draft_message("chat-1", "hello", as_bot="digest-bot")
    assert draft.effect == "propose"
    assert draft.approval_required is True
    assert draft.plan_hash
    assert not any(r["kind"] == "feishu_message_sent" for r in connector.journal.records())


def test_unknown_or_failed_cli_is_fail_closed(tmp_path):
    cli = tmp_path / "lark-cli"
    cli.write_text("#!/bin/sh\nexit 3\n")
    cli.chmod(0o755)
    connector = FeishuConnector(cli, tmp_path / "journal.jsonl")
    with pytest.raises(RuntimeError, match="lark-cli"):
        connector.list_calendar(as_user="alice")
    assert connector.journal.verify()

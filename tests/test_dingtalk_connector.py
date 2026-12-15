from pathlib import Path

import pytest

from loom_agent.connectors.dingtalk import DingTalkConnector


def fake_dws(path: Path):
    path.write_text("""#!/usr/bin/env python3
import json,sys
p=json.load(sys.stdin)
if p['command']=='calendar.list': print(json.dumps({'events':[{'id':'e1','summary':'Ding sync','start':'2026-12-20T09:00:00+08:00'}]}))
elif p['command']=='tasks.list': print(json.dumps({'tasks':[{'id':'t1','title':'Ding task','due':'2026-12-21'}]}))
else: raise SystemExit(2)
""")
    path.chmod(0o755)


def test_dingtalk_manifest_and_readonly_citations(tmp_path):
    cli = tmp_path / "dws"; fake_dws(cli)
    connector = DingTalkConnector(cli, tmp_path / "journal.jsonl")
    assert connector.manifest().effect == "read"
    assert connector.manifest().enabled is False
    events = connector.list_calendar(as_user="alice")
    tasks = connector.list_tasks(as_bot="bot")
    assert events[0].citation == "dingtalk:calendar:e1"
    assert tasks[0].citation == "dingtalk:tasks:t1"
    assert connector.journal.verify()


def test_dingtalk_send_is_draft_only(tmp_path):
    cli = tmp_path / "dws"; fake_dws(cli)
    connector = DingTalkConnector(cli, tmp_path / "journal.jsonl")
    draft = connector.draft_message("chat", "hello", as_bot="bot")
    assert draft.effect == "propose" and draft.approval_required
    assert not any(r["kind"] == "dingtalk_message_sent" for r in connector.journal.records())


def test_dingtalk_rejects_non_allowlisted_command(tmp_path):
    cli = tmp_path / "dws"; fake_dws(cli)
    connector = DingTalkConnector(cli, tmp_path / "journal.jsonl")
    with pytest.raises(PermissionError, match="read-only"):
        connector.run_readonly("message.send", as_user="alice")

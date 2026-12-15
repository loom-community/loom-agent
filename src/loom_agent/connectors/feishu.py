"""Feishu/lark-cli read-only connector and draft-only message surface."""
from __future__ import annotations

import hashlib
import json
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..journal import Journal


@dataclass(frozen=True)
class FeishuManifest:
    name: str = "feishu"
    effect: str = "read"
    enabled: bool = False
    allowed_commands: tuple[str, ...] = ("calendar.list", "tasks.list")


@dataclass(frozen=True)
class FeishuMaterial:
    source: str
    locator: str
    summary: str
    timestamp: str
    citation: str
    identity: str
    external: bool = True


@dataclass(frozen=True)
class FeishuDraft:
    effect: str
    approval_required: bool
    plan_hash: str
    draft_id: str
    identity: str


class FeishuConnector:
    def __init__(self, cli: Path, journal_path: Path):
        self.cli = Path(cli)
        self.journal = Journal(journal_path)

    def manifest(self) -> FeishuManifest:
        return FeishuManifest()

    def _run(self, command: str, *, identity: str) -> dict[str, Any]:
        if command not in self.manifest().allowed_commands and command != "message.draft":
            self.journal.append("connector_denied", {"connector": "feishu", "command": command,
                                                      "identity": identity, "reason": "read-only"})
            raise PermissionError("Feishu connector is read-only; command denied")
        try:
            result = subprocess.run([str(self.cli)], input=json.dumps({"command": command,
                              "identity": identity}), text=True, capture_output=True, check=True)
            return json.loads(result.stdout)
        except (OSError, subprocess.CalledProcessError, json.JSONDecodeError) as exc:
            self.journal.append("connector_failure", {"connector": "feishu", "command": command,
                                                       "identity": identity, "error": type(exc).__name__})
            raise RuntimeError(f"lark-cli {command} failed") from exc

    def run_readonly(self, command: str, *, as_user: str | None = None,
                     as_bot: str | None = None) -> dict[str, Any]:
        identity = self._identity(as_user, as_bot)
        payload = self._run(command, identity=identity)
        self.journal.append("connector_read", {"connector": "feishu", "command": command,
                                                "identity": identity})
        return payload

    @staticmethod
    def _identity(as_user: str | None, as_bot: str | None) -> str:
        if bool(as_user) == bool(as_bot):
            raise ValueError("exactly one of as_user or as_bot is required")
        return f"user:{as_user}" if as_user else f"bot:{as_bot}"

    def list_calendar(self, *, as_user: str | None = None, as_bot: str | None = None) -> list[FeishuMaterial]:
        identity = self._identity(as_user, as_bot)
        rows = self._run("calendar.list", identity=identity).get("events", [])
        return [FeishuMaterial("feishu", f"calendar:{row['id']}", row.get("summary", ""),
                               row.get("start", ""), f"feishu:calendar:{row['id']}", identity) for row in rows]

    def list_tasks(self, *, as_user: str | None = None, as_bot: str | None = None) -> list[FeishuMaterial]:
        identity = self._identity(as_user, as_bot)
        rows = self._run("tasks.list", identity=identity).get("tasks", [])
        return [FeishuMaterial("feishu", f"tasks:{row['id']}", row.get("title", ""),
                               row.get("due", ""), f"feishu:tasks:{row['id']}", identity) for row in rows]

    def draft_message(self, chat_id: str, text: str, *, as_user: str | None = None,
                      as_bot: str | None = None) -> FeishuDraft:
        identity = self._identity(as_user, as_bot)
        digest = hashlib.sha256(json.dumps({"chat_id": chat_id, "text": text,
                                            "identity": identity}, sort_keys=True).encode()).hexdigest()
        self.journal.append("feishu_message_draft", {"chat_id": chat_id, "identity": identity,
                                                       "parameters_hash": digest})
        return FeishuDraft("propose", True, digest, f"draft:{digest[:12]}", identity)

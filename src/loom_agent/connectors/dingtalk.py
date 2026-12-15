"""DingTalk dws read-only connector and draft-only message surface."""
from __future__ import annotations

import hashlib
import json
import subprocess
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from ..journal import Journal


@dataclass(frozen=True)
class DingTalkManifest:
    name: str = "dingtalk"
    effect: str = "read"
    enabled: bool = False
    allowed_commands: tuple[str, ...] = ("calendar.list", "tasks.list")


@dataclass(frozen=True)
class DingTalkMaterial:
    source: str
    locator: str
    summary: str
    timestamp: str
    citation: str
    identity: str
    external: bool = True


@dataclass(frozen=True)
class DingTalkDraft:
    effect: str
    approval_required: bool
    plan_hash: str
    draft_id: str
    identity: str


class DingTalkConnector:
    def __init__(self, cli: Path, journal_path: Path):
        self.cli = Path(cli)
        self.journal = Journal(journal_path)

    def manifest(self) -> DingTalkManifest:
        return DingTalkManifest()

    @staticmethod
    def _identity(as_user: str | None, as_bot: str | None) -> str:
        if bool(as_user) == bool(as_bot):
            raise ValueError("exactly one of as_user or as_bot is required")
        return f"user:{as_user}" if as_user else f"bot:{as_bot}"

    def _run(self, command: str, *, identity: str) -> dict[str, Any]:
        if command not in self.manifest().allowed_commands:
            self.journal.append("connector_denied", {"connector": "dingtalk", "command_sha256": hashlib.sha256(command.encode()).hexdigest(),
                                                      "identity_sha256": hashlib.sha256(identity.encode()).hexdigest(), "reason": "read-only"})
            raise PermissionError("DingTalk connector is read-only; command denied")
        try:
            result = subprocess.run([str(self.cli)], input=json.dumps({"command": command, "identity": identity}),
                                    text=True, capture_output=True, check=True)
            return json.loads(result.stdout)
        except (OSError, subprocess.CalledProcessError, json.JSONDecodeError) as exc:
            self.journal.append("connector_failure", {"connector": "dingtalk", "command_sha256": hashlib.sha256(command.encode()).hexdigest(),
                                                       "identity_sha256": hashlib.sha256(identity.encode()).hexdigest(),
                                                       "error": type(exc).__name__})
            raise RuntimeError(f"dws {command} failed") from exc

    def run_readonly(self, command: str, *, as_user: str | None = None, as_bot: str | None = None) -> dict[str, Any]:
        identity = self._identity(as_user, as_bot)
        payload = self._run(command, identity=identity)
        self.journal.append("connector_read", {"connector": "dingtalk", "command_sha256": hashlib.sha256(command.encode()).hexdigest(),
                                                "identity_sha256": hashlib.sha256(identity.encode()).hexdigest()})
        return payload

    def list_calendar(self, *, as_user: str | None = None, as_bot: str | None = None) -> list[DingTalkMaterial]:
        identity = self._identity(as_user, as_bot)
        rows = self._run("calendar.list", identity=identity).get("events", [])
        return [DingTalkMaterial("dingtalk", f"calendar:{row['id']}", row.get("summary", ""), row.get("start", ""),
                                 f"dingtalk:calendar:{row['id']}", identity) for row in rows]

    def list_tasks(self, *, as_user: str | None = None, as_bot: str | None = None) -> list[DingTalkMaterial]:
        identity = self._identity(as_user, as_bot)
        rows = self._run("tasks.list", identity=identity).get("tasks", [])
        return [DingTalkMaterial("dingtalk", f"tasks:{row['id']}", row.get("title", ""), row.get("due", ""),
                                 f"dingtalk:tasks:{row['id']}", identity) for row in rows]

    def draft_message(self, chat_id: str, text: str, *, as_user: str | None = None, as_bot: str | None = None) -> DingTalkDraft:
        identity = self._identity(as_user, as_bot)
        digest = hashlib.sha256(json.dumps({"chat_id": chat_id, "text": text, "identity": identity}, sort_keys=True).encode()).hexdigest()
        self.journal.append("dingtalk_message_draft", {"chat_id_sha256": hashlib.sha256(chat_id.encode()).hexdigest(),
                                                       "identity_sha256": hashlib.sha256(identity.encode()).hexdigest(),
                                                       "parameters_hash": digest})
        return DingTalkDraft("propose", True, digest, f"draft:{digest[:12]}", identity)

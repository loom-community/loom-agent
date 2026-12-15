"""Route-only relay mode and read-only device bridge protocol."""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
import time
from pathlib import Path
from typing import Any

from ..journal import Journal

_READ_KINDS = {"sms.search", "contacts.search", "notifications.list"}
_FRAME_TYPES = {"ping", "message", "event", "device.result", "result", "call"}


class RouteOnlyRelay:
    """Route frames while persisting only pair/revoke state and payload metadata hashes."""

    def __init__(self, state_path: Path, journal: Journal | None = None):
        self.state_path = Path(state_path)
        self.journal = journal or Journal(self.state_path.with_suffix(".journal.jsonl"))
        self._state: dict[str, dict[str, dict[str, Any]]] = self._load()

    def _load(self) -> dict:
        try:
            value = json.loads(self.state_path.read_text("utf-8"))
            return value if isinstance(value, dict) else {}
        except (OSError, ValueError):
            return {}

    def _save(self) -> None:
        self.state_path.parent.mkdir(parents=True, exist_ok=True)
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=self.state_path.parent,
                                         prefix=".route.", delete=False) as handle:
            json.dump(self._state, handle, sort_keys=True)
            handle.flush()
            os.fsync(handle.fileno())
            temporary = Path(handle.name)
        temporary.replace(self.state_path)

    def pair(self, account_id: str, device_id: str) -> None:
        self._state.setdefault(account_id, {})[device_id] = {"revoked": False, "paired_at": int(time.time())}
        self._save()
        self.journal.append("relay_device_paired", {"account_sha256": hashlib.sha256(account_id.encode()).hexdigest(),
                                                     "device_sha256": hashlib.sha256(device_id.encode()).hexdigest()})

    def revoke(self, account_id: str, device_id: str) -> None:
        self._state.setdefault(account_id, {}).setdefault(device_id, {})["revoked"] = True
        self._save()
        self.journal.append("relay_device_revoked", {"account_sha256": hashlib.sha256(account_id.encode()).hexdigest(),
                                                       "device_sha256": hashlib.sha256(device_id.encode()).hexdigest()})

    def _check(self, account_id: str, device_id: str) -> None:
        device = self._state.get(account_id, {}).get(device_id)
        if device is None or device.get("revoked"):
            raise PermissionError("device is revoked or not paired")

    def _deny(self, account_id: str, sender: str, target: str, reason: str) -> None:
        digest = lambda value: hashlib.sha256(str(value).encode()).hexdigest()
        self.journal.append("relay_route_denied", {"account_sha256": digest(account_id),
                                                     "from_sha256": digest(sender),
                                                     "to_sha256": digest(target),
                                                     "reason": reason})

    def route(self, account_id: str, sender: str, target: str, frame: dict[str, Any]) -> dict[str, Any]:
        self._check(account_id, sender)
        try:
            self._check(account_id, target)
        except PermissionError:
            self._deny(account_id, sender, target, "target revoked or not paired")
            raise
        frame_type = frame.get("type")
        if frame_type not in _FRAME_TYPES:
            self._deny(account_id, sender, target, "unknown frame type")
            raise ValueError("unknown frame type")
        payload = json.dumps(frame, sort_keys=True, ensure_ascii=False, default=str).encode()
        digest = lambda value: hashlib.sha256(str(value).encode()).hexdigest()
        self.journal.append("relay_frame_routed", {"account_sha256": digest(account_id),
                                                     "from_sha256": digest(sender),
                                                     "to_sha256": digest(target),
                                                     "payload_sha256": hashlib.sha256(payload).hexdigest(),
                                                     "frame_type_sha256": hashlib.sha256(str(frame_type).encode()).hexdigest()})
        return frame

    def metadata(self, account_id: str) -> list[dict[str, Any]]:
        account_sha = hashlib.sha256(str(account_id).encode()).hexdigest()
        return [r["payload"] for r in self.journal.records()
                if r["kind"] == "relay_frame_routed" and r["payload"]["account_sha256"] == account_sha]


class DeviceBridge:
    def __init__(self, device_id: str, relay: RouteOnlyRelay | None, account_id: str = ""):
        self.device_id, self.relay, self.account_id = device_id, relay, account_id
        if relay is not None and account_id:
            device = relay._state.get(account_id, {}).get("runtime")
            if device is None:
                relay.pair(account_id, "runtime")

    def handle(self, request: dict[str, Any], *, result: Any) -> dict[str, Any]:
        kind = str(request.get("kind", ""))
        if kind not in _READ_KINDS:
            raise PermissionError("device bridge is read-only")
        response = {"type": "device.result", "request": kind, "device": self.device_id,
                    "content_external": True, "provenance": {"device": self.device_id,
                    "request_kind": kind, "query": str(request.get("query", ""))}, "result": result}
        if self.relay is not None:
            self.relay.route(self.account_id, self.device_id, "runtime", response)
            self.relay.journal.append("device_bridge_result", {"device": self.device_id,
                                                                "account": self.account_id,
                                                                "request_kind": kind,
                                                                "content_external": True})
        return response

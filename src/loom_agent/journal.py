"""Append-only JSONL journal with canonical hash chaining and secret redaction."""

from __future__ import annotations

import fcntl
import hashlib
import json
import os
import re
import threading
from collections.abc import Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

_held = threading.local()
_SECRET_KEY = re.compile(r"(?i)(api[_-]?key|access[_-]?token|token|password|password|secret|authorization)")
_SECRET_TEXT = re.compile(
    r"(?i)\b(api[_-]?key|access[_-]?token|token|password|password|secret|authorization)"
    r"\s*[:=]\s*([^,;\s]+)"
)


def _digest(value: object) -> str:
    return hashlib.sha256(str(value).encode("utf-8")).hexdigest()


def _redact_text_match(match: re.Match[str]) -> str:
    secret = match.group(2)
    if secret.startswith("[redacted-sha256:"):
        return match.group(0)
    return f"{match.group(1)}=[redacted-sha256:{_digest(secret)}]"


def redact(value: Any) -> Any:
    """Replace likely secrets with one-way hashes before persistence; safely repeatable."""
    if isinstance(value, dict):
        return {
            str(key): (
                item if str(key) in {"input_tokens", "output_tokens"} and type(item) is int
                else {"redacted_sha256": _digest(item)} if _SECRET_KEY.search(str(key)) else redact(item)
            )
            for key, item in value.items()
        }
    if isinstance(value, list):
        return [redact(item) for item in value]
    if isinstance(value, str):
        return _SECRET_TEXT.sub(_redact_text_match, value)
    return value


def canonical(value: Any) -> str:
    return json.dumps(value, sort_keys=True, separators=(",", ":"), ensure_ascii=False)


class Journal:
    def __init__(self, path: Path):
        self.path = path

    def append(self, kind: str, payload: dict[str, Any]) -> dict[str, Any]:
        with self.locked():
            records = list(self.records())
            if records and not self.verify():
                raise ValueError("refusing to append to an invalid journal")
            seq = len(records) + 1
            previous = records[-1]["hash"] if records else "0" * 64
            body = {"seq": seq, "kind": kind, "payload": redact(payload), "prev_hash": previous}
            body["hash"] = hashlib.sha256(canonical(body).encode("utf-8")).hexdigest()
            self.path.parent.mkdir(parents=True, exist_ok=True)
            with self.path.open("a", encoding="utf-8") as stream:
                stream.write(canonical(body) + "\n")
            return body

    @contextmanager
    def locked(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        lock_path = self.path.resolve().with_suffix('.jsonl.lock')
        active = _held.__dict__.setdefault(os.getpid(), set())
        if lock_path in active:
            yield self
            return
        with lock_path.open('a+') as handle:
            fcntl.flock(handle, fcntl.LOCK_EX)
            active.add(lock_path)
            try:
                yield self
            finally:
                active.remove(lock_path)

    def records(self) -> Iterator[dict[str, Any]]:
        if not self.path.exists():
            return
        with self.path.open(encoding="utf-8") as stream:
            for line in stream:
                if line.strip():
                    yield json.loads(line)

    def verify(self) -> bool:
        previous = "0" * 64
        try:
            for expected_seq, record in enumerate(self.records(), 1):
                if record.get("seq") != expected_seq or record.get("prev_hash") != previous:
                    return False
                expected_hash = record.get("hash")
                unhashed = {key: value for key, value in record.items() if key != "hash"}
                actual_hash = hashlib.sha256(canonical(unhashed).encode("utf-8")).hexdigest()
                if expected_hash != actual_hash:
                    return False
                previous = expected_hash
        except (OSError, json.JSONDecodeError, TypeError):
            return False
        return True

    def read(self, seq: int) -> dict[str, Any] | None:
        return next((record for record in self.records() if record["seq"] == seq), None)

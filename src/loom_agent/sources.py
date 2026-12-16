"""Read-only M2 source adapters with provenance-carrying material items.

ICS support is a declared basic subset: VEVENT blocks with DTSTART/DTEND/SUMMARY
and RRULE FREQ=DAILY|WEEKLY with INTERVAL/COUNT/UNTIL. Anything else (other
FREQ values, BY* parts, malformed dates, unknown TZID, missing DTSTART) fails
closed with a ValueError that ``collect`` records as a source diagnostic.
"""
from __future__ import annotations

import imaplib
import math
import os
import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any
from zoneinfo import ZoneInfo


@dataclass(frozen=True)
class Material:
    source: str
    locator: str
    timestamp: str
    summary: str
    external: bool = False
    def citation(self) -> str:
        return f"{self.source}:{self.locator}"


def _safe_file(path: Path, roots: list[Path], max_bytes: int) -> str:
    if path.is_symlink() or path.stat().st_size > max_bytes:
        raise ValueError("symlink or file size limit")
    resolved = path.resolve(strict=True)
    if not any(os.path.commonpath((str(resolved), str(root.resolve()))) == str(root.resolve()) for root in roots):
        raise ValueError("path escapes configured directory")
    return resolved.read_text(encoding="utf-8", errors="replace")


def read_local_files(paths: list[str], *, root: Path, max_bytes: int = 1_000_000) -> list[Material]:
    result = []
    configured_root = root.resolve()
    for raw in paths:
        path = Path(raw).expanduser()
        if not path.is_absolute():
            path = configured_root / path
        text = _safe_file(path, [configured_root], max_bytes)
        result.append(Material("local_files", str(path.resolve()), datetime.now(UTC).isoformat(), text[:10000]))
    return result


_RRULE_STEPS = {"DAILY": timedelta(days=1), "WEEKLY": timedelta(weeks=1)}
_RRULE_PARTS = {"FREQ", "INTERVAL", "COUNT", "UNTIL"}
_RRULE_MAX_OCCURRENCES = 1000


def _parse_dt(value: str, tzid: str | None = None, *, all_day: bool = False) -> datetime:
    value = value.strip()
    try:
        if all_day or re.fullmatch(r"\d{8}", value):
            return datetime.strptime(value, "%Y%m%d").replace(tzinfo=UTC)
        if value.endswith("Z"):
            return datetime.strptime(value[:-1], "%Y%m%dT%H%M%S").replace(tzinfo=UTC)
        naive = datetime.strptime(value, "%Y%m%dT%H%M%S")
        if tzid:
            return naive.replace(tzinfo=ZoneInfo(tzid)).astimezone(UTC)
        return naive.replace(tzinfo=UTC)  # floating times are read as UTC (declared)
    except (ValueError, TypeError, KeyError) as exc:
        raise ValueError(f"invalid ICS date/time {value!r} (TZID={tzid!r})") from exc


def _unfold(text: str) -> list[str]:
    lines: list[str] = []
    for line in text.replace("\r\n", "\n").splitlines():
        if line.startswith((" ", "\t")) and lines:
            lines[-1] += line[1:]
        else:
            lines.append(line.strip())
    return lines


def _vevents(lines: list[str]) -> list[dict[str, tuple[str, dict[str, str]]]]:
    events, current = [], None
    for line in lines:
        if line == "BEGIN:VEVENT":
            if current is not None:
                raise ValueError("malformed ICS: nested BEGIN:VEVENT")
            current = {}
        elif line == "END:VEVENT":
            if current is None:
                raise ValueError("malformed ICS: END:VEVENT without BEGIN:VEVENT")
            events.append(current)
            current = None
        elif current is not None and ":" in line:
            key, value = line.split(":", 1)
            name, *params = key.split(";")
            current[name.upper()] = (value, dict(
                piece.split("=", 1) for piece in params if "=" in piece))
    if current is not None:
        raise ValueError("malformed ICS: unterminated VEVENT")
    return events


def _expand_rrule(rule: str, start: datetime, now: datetime, end: datetime) -> list[datetime]:
    parts: dict[str, str] = {}
    for piece in rule.split(";"):
        if "=" not in piece:
            raise ValueError(f"malformed RRULE {rule!r}")
        key, value = piece.split("=", 1)
        parts[key.upper()] = value
    freq = parts.get("FREQ", "").upper()
    if freq not in _RRULE_STEPS:
        raise ValueError(f"unsupported RRULE FREQ={freq or '(missing)'}; "
                         "supported subset: DAILY/WEEKLY with INTERVAL/COUNT/UNTIL")
    if set(parts) - _RRULE_PARTS:
        raise ValueError(f"unsupported RRULE parts {sorted(set(parts) - _RRULE_PARTS)}; "
                         "supported subset: DAILY/WEEKLY with INTERVAL/COUNT/UNTIL")
    if "COUNT" in parts and "UNTIL" in parts:
        raise ValueError(f"malformed RRULE {rule!r}: COUNT and UNTIL are mutually exclusive")
    try:
        interval = int(parts.get("INTERVAL", "1"))
        count = int(parts["COUNT"]) if "COUNT" in parts else None
    except ValueError as exc:
        raise ValueError(f"malformed RRULE {rule!r}") from exc
    if interval < 1 or (count is not None and count < 1):
        raise ValueError(f"malformed RRULE {rule!r}: INTERVAL/COUNT must be positive")
    until = _parse_dt(parts["UNTIL"]) if "UNTIL" in parts else None
    step = _RRULE_STEPS[freq] * interval
    current, occurrences = start, []
    if count is None and until is None and current < now:
        current += step * math.ceil((now - current) / step)  # align infinite rules to the window
    while True:
        if (until is not None and current > until) or current > end:
            break
        if count is not None and len(occurrences) >= count:
            break
        if len(occurrences) >= _RRULE_MAX_OCCURRENCES:
            raise ValueError(f"RRULE expansion exceeded {_RRULE_MAX_OCCURRENCES} occurrences")
        occurrences.append(current)
        current += step
    return occurrences


def read_ics(paths: list[str], *, root: Path, future_days: int = 7, max_bytes: int = 1_000_000) -> list[Material]:
    now, end, result = datetime.now(UTC), datetime.now(UTC) + timedelta(days=future_days), []
    for raw in paths:
        path = Path(raw).expanduser()
        if not path.is_absolute(): path = root / path
        text = _safe_file(path, [root.resolve()], max_bytes)
        for fields in _vevents(_unfold(text)):
            if "DTSTART" not in fields:
                raise ValueError("malformed ICS: VEVENT missing DTSTART")
            value, params = fields["DTSTART"]
            start = _parse_dt(value, params.get("TZID"), all_day=params.get("VALUE") == "DATE")
            if "DTEND" in fields:
                end_value, end_params = fields["DTEND"]
                _parse_dt(end_value, end_params.get("TZID"), all_day=end_params.get("VALUE") == "DATE")
            summary = fields.get("SUMMARY", ("(untitled event)", {}))[0]
            occurrences = ([start] if "RRULE" not in fields
                           else _expand_rrule(fields["RRULE"][0], start, now, end))
            for occurrence in occurrences:
                if now <= occurrence <= end:
                    result.append(Material("ics", f"{path.resolve()}@{occurrence.isoformat()}",
                                           occurrence.isoformat(), summary))
    return result


def search_web(query: str, *, max_results: int = 5) -> list[Material]:
    if not query: return []
    try:
        from ddgs import DDGS
        rows = DDGS().text(query, max_results=max_results)
    except Exception as exc:
        raise RuntimeError(f"web_search failed: {type(exc).__name__}") from exc
    return [Material("web_search", str(row.get("href") or row.get("url") or "unknown"), datetime.now(UTC).isoformat(), str(row.get("body") or row.get("title") or ""), True) for row in rows]


def collect(config: Any, connectors: dict[str, Any] | None = None, journal: Any | None = None) -> tuple[list[Material], list[str]]:
    items, skipped = [], []
    if config.sources.get("local_files"):
        try: items.extend(read_local_files(config.local_files, root=config.data_dir, max_bytes=config.max_file_bytes))
        except (OSError, ValueError, UnicodeError, AttributeError, TypeError) as exc:
            skipped.append(f"local_files: {type(exc).__name__}")
            if journal: journal.append("source_failure", {"source": "local_files", "error": type(exc).__name__})
    else:
        skipped.append("local_files disabled")
        if journal: journal.append("source_skipped", {"source": "local_files", "reason": "disabled"})
    if config.sources.get("ics"):
        try: items.extend(read_ics(config.ics, root=config.data_dir, future_days=config.ics_future_days, max_bytes=config.max_file_bytes))
        except (OSError, ValueError, UnicodeError, AttributeError, TypeError) as exc:
            skipped.append(f"ics: rrule/source failure {type(exc).__name__}")
            if journal: journal.append("source_failure", {"source": "ics", "error": type(exc).__name__})
    else:
        skipped.append("ics disabled")
        if journal: journal.append("source_skipped", {"source": "ics", "reason": "disabled"})
    if config.sources.get("web_search"):
        try: items.extend(search_web(config.web_search_query, max_results=config.web_search_max_results))
        except (OSError, RuntimeError, ValueError, AttributeError, TypeError, KeyError) as exc:
            skipped.append(f"web_search: {type(exc).__name__}")
            if journal: journal.append("source_failure", {"source": "web_search", "error": type(exc).__name__})
    else:
        skipped.append("web_search disabled")
        if journal: journal.append("source_skipped", {"source": "web_search", "reason": "disabled"})
    # Optional connector adapters are injected by the application; their manifest defaults
    # remain disabled and each adapter owns its journal provenance.
    if connectors is None:
        import os

        from .connectors.dingtalk import DingTalkConnector
        from .connectors.feishu import FeishuConnector
        from .connectors.imap import ImapConnector
        connectors = {}
        if os.environ.get("LOOM_FEISHU_CLI"):
            connectors["feishu"] = FeishuConnector(os.environ["LOOM_FEISHU_CLI"], config.data_dir / "journal.jsonl")
        if os.environ.get("LOOM_DINGTALK_CLI"):
            connectors["dingtalk"] = DingTalkConnector(os.environ["LOOM_DINGTALK_CLI"], config.data_dir / "journal.jsonl")
        if os.environ.get("LOOM_IMAP_HOST"):
            connectors["imap"] = ImapConnector(config.data_dir / "journal.jsonl")
    for name, method in (("feishu", "list_calendar"), ("dingtalk", "list_calendar"), ("imap", "search")):
        adapter = connectors.get(name)
        if adapter is None:
            if journal: journal.append("source_skipped", {"source": name, "reason": "disabled"})
            continue
        try:
            if name == "imap":
                rows = getattr(adapter, method)("UNSEEN")
            else:
                rows = getattr(adapter, method)(as_bot="digest")
            items.extend(Material(name, row.locator, row.timestamp, row.summary, True) for row in rows)
        except (OSError, RuntimeError, ValueError, KeyError, AttributeError, TypeError, imaplib.IMAP4.error) as exc:
            skipped.append(f"{name}: {type(exc).__name__}")
            if journal: journal.append("source_failure", {"source": name, "error": type(exc).__name__})
    return items, skipped

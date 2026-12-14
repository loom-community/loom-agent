"""Read-only M2 source adapters with provenance-carrying material items."""
from __future__ import annotations

import os
import re
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any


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


_DT_RE = re.compile(r"^DTSTART(?:;[^:]+)?:(.+)$")

def _parse_dt(value: str) -> datetime:
    value = value.strip()
    if re.fullmatch(r"\d{8}", value):
        return datetime.strptime(value, "%Y%m%d").replace(tzinfo=UTC)
    if value.endswith("Z"):
        return datetime.strptime(value[:-1], "%Y%m%dT%H%M%S").replace(tzinfo=UTC)
    return datetime.strptime(value[:15], "%Y%m%dT%H%M%S").replace(tzinfo=UTC)


def read_ics(paths: list[str], *, root: Path, future_days: int = 7, max_bytes: int = 1_000_000) -> list[Material]:
    now, end, result = datetime.now(UTC), datetime.now(UTC) + timedelta(days=future_days), []
    for raw in paths:
        path = Path(raw).expanduser()
        if not path.is_absolute(): path = root / path
        text = _safe_file(path, [root.resolve()], max_bytes)
        lines = [line.strip() for line in text.replace("\r\n", "\n").splitlines()]
        for index, line in enumerate(lines):
            match = _DT_RE.match(line)
            if not match: continue
            try: start = _parse_dt(match.group(1))
            except (ValueError, TypeError): continue
            if not now <= start <= end: continue
            fields = {}
            for candidate in lines[index + 1:index + 8]:
                if ":" not in candidate: continue
                key, value = candidate.split(":", 1); fields[key.split(";", 1)[0]] = value
                if key == "END:VEVENT": break
            summary = fields.get("SUMMARY", "(untitled event)")
            result.append(Material("ics", f"{path.resolve()}@{start.isoformat()}", start.isoformat(), summary))
    return result


def search_web(query: str, *, max_results: int = 5) -> list[Material]:
    if not query: return []
    try:
        from ddgs import DDGS
        rows = DDGS().text(query, max_results=max_results)
    except Exception as exc:
        raise RuntimeError(f"web_search failed: {type(exc).__name__}") from exc
    return [Material("web_search", str(row.get("href") or row.get("url") or "unknown"), datetime.now(UTC).isoformat(), str(row.get("body") or row.get("title") or ""), True) for row in rows]


def collect(config: Any) -> tuple[list[Material], list[str]]:
    items, skipped = [], []
    if config.sources.get("local_files"):
        try: items.extend(read_local_files(config.local_files, root=config.data_dir, max_bytes=config.max_file_bytes))
        except (OSError, ValueError, UnicodeError) as exc: skipped.append(f"local_files: {exc}")
    else: skipped.append("local_files disabled")
    if config.sources.get("ics"):
        try: items.extend(read_ics(config.ics, root=config.data_dir, future_days=config.ics_future_days, max_bytes=config.max_file_bytes))
        except (OSError, ValueError, UnicodeError) as exc: skipped.append(f"ics: {exc}")
    else: skipped.append("ics disabled")
    if config.sources.get("web_search"):
        try: items.extend(search_web(config.web_search_query, max_results=config.web_search_max_results))
        except RuntimeError as exc: skipped.append(str(exc))
    else: skipped.append("web_search disabled")
    return items, skipped

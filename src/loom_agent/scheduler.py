"""M2 foreground polling scheduler for daily time and local-file events."""
from __future__ import annotations

import hashlib
import time
from datetime import datetime
from pathlib import Path

from .workflows import daily_digest


class SingleWriter:
    def __init__(self, path: Path):
        self.path, self.handle = path, None

    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.handle = self.path.open("a+", encoding="utf-8")
        try:
            import fcntl
            fcntl.flock(self.handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except (ImportError, OSError):
            self.handle.close()
            self.handle = None
            raise RuntimeError("another loom-agent writer is active") from None
        return self

    def __exit__(self, *_):
        import fcntl
        fcntl.flock(self.handle, fcntl.LOCK_UN)
        self.handle.close()


def _signature(config) -> tuple:
    if not config.sources.get("local_files"):
        return ()
    entries = []
    root = config.data_dir.resolve()
    max_bytes = int(getattr(config, "max_file_bytes", 1_000_000))
    for raw in config.local_files:
        path = Path(raw).expanduser()
        if not path.is_absolute():
            path = config.data_dir / path
        try:
            stat = path.lstat()
            resolved = path.resolve(strict=True)
            if (path.is_symlink() or not path.is_file() or stat.st_size > max_bytes
                    or root not in resolved.parents and resolved != root):
                entries.append((str(path), "unsafe", stat.st_mtime_ns, stat.st_size))
                continue
            digest = hashlib.sha256(path.read_bytes()).hexdigest()
            entries.append((str(path), stat.st_mtime_ns, stat.st_size, digest))
        except FileNotFoundError:
            entries.append((str(path), None, None, None))
    return tuple(entries)


def run_scheduler(config, journal, *, model=None, interval: float = 30.0,
                  stop=None, clock=None) -> None:
    """Poll until Ctrl-C or stop(); log each trigger separately from digest suppression."""
    last_signature = None
    last_scheduled_day = None
    clock = clock or datetime.now
    with SingleWriter(config.data_dir / "agent.lock"):
        try:
            while stop is None or not stop():
                signature = _signature(config)
                now = clock()
                day = now.date().isoformat()
                timed = now.strftime("%H:%M") == config.digest_time and last_scheduled_day != day
                changed = last_signature is not None and signature != last_signature
                if timed or changed:
                    if timed:
                        last_scheduled_day = day
                    for trigger in (["time"] if timed else []) + (["file_event"] if changed else []):
                        journal.append("scheduler_trigger", {"type": trigger, "date": day})
                    try:
                        daily_digest(config, journal=journal, model=model)
                    except (PermissionError, RuntimeError) as exc:
                        # A budget or STOP decision suppresses this tick. The
                        # foreground scheduler remains available for a later
                        # tick or explicit resume.
                        journal.append("scheduler_suppressed", {
                            "date": day, "error": type(exc).__name__})
                last_signature = signature
                time.sleep(interval)
        except KeyboardInterrupt:
            return

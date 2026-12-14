"""M2 foreground scheduler for digest time and local-file changes."""
from __future__ import annotations

import time
from datetime import datetime
from pathlib import Path

from .workflows import daily_digest


class SingleWriter:
    def __init__(self, path: Path): self.path, self.handle = path, None
    def __enter__(self):
        self.path.parent.mkdir(parents=True, exist_ok=True)
        self.handle = self.path.open("a+", encoding="utf-8")
        try:
            import fcntl
            fcntl.flock(self.handle, fcntl.LOCK_EX | fcntl.LOCK_NB)
        except (ImportError, OSError):
            self.handle.close(); self.handle = None
            raise RuntimeError("another loom-agent writer is active")
        return self
    def __exit__(self, *_):
        import fcntl
        fcntl.flock(self.handle, fcntl.LOCK_UN); self.handle.close()

def run_scheduler(config, journal, *, model=None, interval: float = 30.0, stop=None) -> None:
    last_signature = None
    ran_today = False
    with SingleWriter(config.data_dir / "agent.lock"):
        try:
            while stop is None or not stop():
                signature = tuple((p, Path(p).stat().st_mtime_ns) for p in config.local_files if Path(p).exists())
                now = datetime.now().strftime("%H:%M")
                if (now == config.digest_time and not ran_today) or (last_signature is not None and signature != last_signature):
                    daily_digest(config, journal=journal, model=model)
                    ran_today = now == config.digest_time
                last_signature = signature
                time.sleep(interval)
        except KeyboardInterrupt:
            return

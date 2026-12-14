"""File-backed M3 emergency stop without importing policy modules."""
from __future__ import annotations

import os
from pathlib import Path
from typing import Any


class KillSwitch:
    """A STOP sentinel that blocks side-effecting capabilities until resumed."""

    def __init__(self, path_or_data_dir: Path, journal: Any):
        path = Path(path_or_data_dir)
        self.path = path if path.name == "STOP" else path / "STOP"
        self.journal = journal

    def is_stopped(self) -> bool:
        return os.path.lexists(self.path)

    @property
    def stopped(self) -> bool:
        return self.is_stopped()

    def stop(self) -> None:
        self.path.parent.mkdir(parents=True, exist_ok=True)
        if self.path.is_symlink():
            raise PermissionError("kill switch STOP path may not be a symlink")
        self.path.write_text("STOP\n", encoding="utf-8")
        self.journal.append("kill_switch", {"state": "stopped", "path": str(self.path)})

    def resume(self) -> None:
        try:
            self.path.unlink()
        except FileNotFoundError:
            pass
        self.journal.append("kill_switch", {"state": "resumed", "path": str(self.path)})

    def require(self, effect: Any) -> bool:
        name = getattr(effect, "value", effect)
        if self.is_stopped() and str(name) in {"write", "external", "irreversible"}:
            self.journal.append("kill_switch", {"state": "blocked", "effect": str(name),
                                                  "path": str(self.path)})
            raise PermissionError("kill switch is active")
        return True

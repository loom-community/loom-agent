"""M3 dual budget accounting with durable per-day reservations."""
from __future__ import annotations

import math
from contextlib import contextmanager
from datetime import date
from pathlib import Path
from typing import Any


class BudgetExceeded(RuntimeError):
    """A reservation would exceed one of the configured daily ceilings."""


class DualBudget:
    """Persist and enforce money/reach/approval/digest-item daily ceilings."""

    def __init__(self, money: float, reach: int, approvals: int, digest_items: int,
                 *, data_dir: Path | None = None, journal: Any | None = None):
        raw_limits = {"money": money, "reach": reach, "approvals": approvals,
                      "digest_items": digest_items}
        if any(not self._finite_nonnegative(value) for value in raw_limits.values()):
            raise ValueError("budget limits must be finite and non-negative")
        self.limits = {"money": min(float(money), 5.0), "reach": min(int(reach), 3),
                       "approvals": min(int(approvals), 3), "digest_items": min(int(digest_items), 3)}
        self.journal = journal
        self._state = {key: 0.0 if key == "money" else 0 for key in self.limits}
        self._day = date.today().isoformat()


    @classmethod
    def from_config(cls, config: Any, journal: Any) -> DualBudget:
        return cls(config.daily_budget_yuan, config.daily_reach_limit,
                   config.daily_approval_limit, config.digest_max_items,
                   data_dir=Path(config.data_dir), journal=journal)

    def snapshot(self) -> dict[str, float | int]:
        with self._lock():
            if self.journal is not None:
                self._state = self._journal_state()
            return dict(self._state)

    def reserve(self, *, money: float = 0.0, reach: int = 0, approvals: int = 0,
                digest_items: int = 0) -> dict[str, float | int]:
        raw = {"money": money, "reach": reach, "approvals": approvals, "digest_items": digest_items}
        if any(not self._finite_nonnegative(value) for value in raw.values()):
            raise ValueError("budget reservations must be finite and non-negative")
        request = {"money": float(money), "reach": int(reach), "approvals": int(approvals),
                   "digest_items": int(digest_items)}
        with self._lock():
            if self.journal is not None:
                self._state = self._journal_state()
            elif self._day != date.today().isoformat():
                self._state = {key: 0.0 if key == "money" else 0 for key in self.limits}
                self._day = date.today().isoformat()
            projected = {key: self._state[key] + value for key, value in request.items()}
            exceeded = {key: projected[key] for key in self.limits
                        if projected[key] > self.limits[key]}
            if exceeded:
                payload = {"requested": request, "current": self._state,
                           "limits": self.limits, "exceeded": exceeded,
                           "date": date.today().isoformat()}
                if self.journal is not None:
                    self.journal.append("budget_exceeded", payload)
                raise BudgetExceeded(f"daily budget exceeded: {', '.join(exceeded)}")
            self._state = projected
            if self.journal is not None:
                self.journal.append("budget_reserved", {"date": date.today().isoformat(),
                                                          "reservation": request,
                                                          "snapshot": self._state})
            return self.snapshot()

    def release(self, *, money: float = 0.0, reach: int = 0, approvals: int = 0,
                digest_items: int = 0) -> dict[str, float | int]:
        raw = {"money": money, "reach": reach, "approvals": approvals,
               "digest_items": digest_items}
        if any(not self._finite_nonnegative(value) for value in raw.values()):
            raise ValueError("budget releases must be finite and non-negative")
        release = {"money": float(money), "reach": int(reach),
                   "approvals": int(approvals), "digest_items": int(digest_items)}
        with self._lock():
            if self.journal is not None:
                self._state = self._journal_state()
            elif self._day != date.today().isoformat():
                self._state = {key: 0.0 if key == "money" else 0 for key in self.limits}
                self._day = date.today().isoformat()
            projected = {key: self._state[key] - value for key, value in release.items()}
            if any(value < 0 for value in projected.values()):
                raise ValueError("budget release exceeds current reservation")
            self._state = projected
            if self.journal is not None:
                self.journal.append("budget_released", {"date": date.today().isoformat(),
                                                         "release": release,
                                                         "snapshot": self._state})
            return self.snapshot()

    def _journal_state(self) -> dict[str, float | int]:
        state = {key: 0.0 if key == "money" else 0 for key in self.limits}
        if self.journal is None:
            return state
        today = date.today().isoformat()
        for record in self.journal.records():
            payload = record.get("payload", {})
            if payload.get("date") != today:
                continue
            if record.get("kind") == "budget_reserved":
                values = payload.get("reservation", {})
                sign = 1
            elif record.get("kind") == "budget_released":
                values = payload.get("release", {})
                sign = -1
            else:
                continue
            for key in state:
                value = float(values.get(key, 0)) if key == "money" else int(values.get(key, 0))
                state[key] += sign * value
        return state

    @staticmethod
    def _finite_nonnegative(value: Any) -> bool:
        try:
            return type(value) is not bool and math.isfinite(float(value)) and value >= 0
        except (TypeError, ValueError):
            return False

    @contextmanager
    def _lock(self):
        if self.journal is not None and callable(getattr(self.journal, "locked", None)):
            with self.journal.locked():
                yield
            return
        # Direct DualBudget instances without a journal are intentionally
        # process-local. Durable and cross-process accounting requires journal.
        yield

"""Strict TOML configuration and M1 defaults."""

from __future__ import annotations

import re
import tomllib
from dataclasses import asdict, dataclass, field
from pathlib import Path
from typing import Any

SOURCE_NAMES = {"local_files", "ics", "web_search"}


@dataclass(frozen=True)
class Config:
    data_dir: Path = Path("~/.loom/agent")
    digest_time: str = "08:30"
    digest_max_items: int = 3
    daily_budget_yuan: float = 5.0
    daily_reach_limit: int = 3
    daily_approval_limit: int = 3
    update_channel: str = "stable"
    sources: dict[str, bool] = field(default_factory=lambda: dict.fromkeys(SOURCE_NAMES, False))

    @classmethod
    def load(cls, path: Path) -> Config:
        try:
            raw = tomllib.loads(path.read_text(encoding="utf-8"))
        except (OSError, UnicodeError, tomllib.TOMLDecodeError) as exc:
            raise ValueError(f"invalid config: {exc}") from exc
        if set(raw) != {
            "data_dir",
            "digest_time",
            "digest_max_items",
            "daily_budget_yuan",
            "daily_reach_limit",
            "daily_approval_limit",
            "update_channel",
            "sources",
        }:
            raise ValueError("config must contain exactly the documented keys")
        sources = raw["sources"]
        if not isinstance(sources, dict) or set(sources) != SOURCE_NAMES:
            raise ValueError("sources must define exactly local_files, ics, web_search")
        if any(type(value) is not bool for value in sources.values()):
            raise ValueError("source switches must be booleans")
        if not isinstance(raw["data_dir"], str) or not raw["data_dir"]:
            raise ValueError("data_dir must be a non-empty path")
        if not isinstance(raw["digest_time"], str) or not re.fullmatch(
            r"(?:[01]\d|2[0-3]):[0-5]\d", raw["digest_time"]
        ):
            raise ValueError("digest_time must be a valid HH:MM time")
        cls._number(raw, "digest_max_items", minimum=1, integer=True)
        cls._number(raw, "daily_budget_yuan", minimum=0)
        cls._number(raw, "daily_reach_limit", minimum=0, integer=True)
        cls._number(raw, "daily_approval_limit", minimum=0, integer=True)
        if raw["update_channel"] not in {"stable", "beta"}:
            raise ValueError("update_channel must be stable or beta")
        return cls(
            data_dir=Path(raw["data_dir"]).expanduser(),
            digest_time=raw["digest_time"],
            digest_max_items=raw["digest_max_items"],
            daily_budget_yuan=float(raw["daily_budget_yuan"]),
            daily_reach_limit=raw["daily_reach_limit"],
            daily_approval_limit=raw["daily_approval_limit"],
            update_channel=raw["update_channel"],
            sources=dict(sources),
        )

    @staticmethod
    def _number(raw: dict[str, Any], key: str, *, minimum: float, integer: bool = False) -> None:
        value = raw[key]
        valid_type = type(value) is int if integer else type(value) in {int, float}
        if not valid_type or value < minimum:
            raise ValueError(f"{key} is invalid")

    def write(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(
            f'data_dir = "{self.data_dir}"\n'
            f'digest_time = "{self.digest_time}"\n'
            f"digest_max_items = {self.digest_max_items}\n"
            f"daily_budget_yuan = {self.daily_budget_yuan}\n"
            f"daily_reach_limit = {self.daily_reach_limit}\n"
            f"daily_approval_limit = {self.daily_approval_limit}\n"
            f'update_channel = "{self.update_channel}"\n\n'
            "[sources]\n"
            f"local_files = {str(self.sources['local_files']).lower()}\n"
            f"ics = {str(self.sources['ics']).lower()}\n"
            f"web_search = {str(self.sources['web_search']).lower()}\n",
            encoding="utf-8",
        )

    def as_dict(self) -> dict[str, Any]:
        return asdict(self)

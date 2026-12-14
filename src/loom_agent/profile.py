"""Profile projection helpers."""

from pathlib import Path


def read(path: Path) -> str:
    return path.read_text() if path.exists() else ""

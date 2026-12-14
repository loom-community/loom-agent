"""Personal application assembly: config-driven journal and memory ledger."""

from .config import Config
from .journal import Journal
from .memory import Memory


class PersonalApp:
    def __init__(self, config: Config):
        self.config = config
        root = config.data_dir
        self.journal = Journal(root / "journal.jsonl")
        self.memory = Memory(root / "memory.sqlite", self.journal, root / "profile.md")

from loom.models import ScriptedModel

from loom_agent.config import Config
from loom_agent.journal import Journal
from loom_agent.sources import Material
from loom_agent.workflows import daily_digest


class Connector:
    def __init__(self, rows): self.rows = rows
    def list_calendar(self, **kwargs): return self.rows


def test_enabled_connector_material_reaches_digest(tmp_path):
    cfg = Config(data_dir=tmp_path, sources={"local_files": False, "ics": False, "web_search": False})
    connector = Connector([Material("feishu", "calendar:e1", "2026-12-20", "Sync", True)])
    journal = Journal(tmp_path / "journal.jsonl")
    result = daily_digest(cfg, journal=journal, model=None, connectors={"feishu": connector})
    assert result["item_count"] == 1
    assert result["items"][0]["citation"] == "feishu:calendar:e1"


def test_disabled_connector_does_not_enter_digest(tmp_path):
    cfg = Config(data_dir=tmp_path, sources={"local_files": False, "ics": False, "web_search": False})
    result = daily_digest(cfg, journal=Journal(tmp_path / "journal.jsonl"), model=ScriptedModel([]), connectors={})
    assert result["item_count"] == 0

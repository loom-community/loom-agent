from loom.models import ScriptedModel

from loom_agent.config import Config
from loom_agent.connectors.imap import ImapConnector
from loom_agent.journal import Journal
from loom_agent.sources import Material
from loom_agent.workflows import daily_digest


class Connector:
    def __init__(self, rows): self.rows = rows
    def list_calendar(self, **kwargs): return self.rows


class FakeImap:
    def __init__(self, host, timeout=0): self.logged_out = False
    def login(self, user, password): return "OK", [b"logged"]
    def select(self, mailbox, readonly=True): return "OK", [b"1"]
    def search(self, _charset, query): return "OK", [b"7"]
    def logout(self): self.logged_out = True


def test_enabled_connector_material_reaches_digest(tmp_path):
    cfg = Config(data_dir=tmp_path, sources={"local_files": False, "ics": False, "web_search": False})
    connector = Connector([Material("feishu", "calendar:e1", "2026-12-20", "Sync", True)])
    journal = Journal(tmp_path / "journal.jsonl")
    result = daily_digest(cfg, journal=journal, model=None, connectors={"feishu": connector})
    assert result["item_count"] == 1
    assert result["items"][0]["citation"] == "feishu:calendar:e1"


def test_enabled_imap_material_reaches_digest_and_journal(tmp_path, monkeypatch):
    monkeypatch.setenv("LOOM_IMAP_HOST", "fake")
    monkeypatch.setenv("LOOM_IMAP_USER", "u")
    monkeypatch.setenv("LOOM_IMAP_PASSWORD_REF", "P")
    monkeypatch.setenv("P", "pw")
    journal = Journal(tmp_path / "journal.jsonl")
    result = daily_digest(Config(data_dir=tmp_path, sources={"local_files": False, "ics": False, "web_search": False}),
                          journal=journal, model=None, connectors={"imap": ImapConnector(journal.path, client_factory=FakeImap)})
    assert result["items"][0]["citation"] == "imap:INBOX:7"
    assert any(r["kind"] == "connector_read" for r in journal.records())


def test_disabled_connector_does_not_enter_digest(tmp_path):
    cfg = Config(data_dir=tmp_path, sources={"local_files": False, "ics": False, "web_search": False})
    result = daily_digest(cfg, journal=Journal(tmp_path / "journal.jsonl"), model=ScriptedModel([]), connectors={})
    assert result["item_count"] == 0

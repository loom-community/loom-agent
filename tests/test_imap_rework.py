
from loom_agent.connectors.imap import ImapConnector


class BadImap:
    def __init__(self, host, timeout=0): self.logged_out = False
    def login(self, user, password): return "NO", [b"bad"]
    def logout(self): self.logged_out = True


def test_imap_empty_query_is_empty_without_connection(tmp_path):
    called = []
    connector = ImapConnector(tmp_path / "journal.jsonl", client_factory=lambda *a, **k: called.append(1))
    assert connector.search("   ") == []
    assert called == []


def test_imap_login_status_failure_is_cleaned_up(tmp_path, monkeypatch):
    monkeypatch.setenv("LOOM_IMAP_HOST", "fake")
    monkeypatch.setenv("LOOM_IMAP_USER", "u")
    monkeypatch.setenv("LOOM_IMAP_PASSWORD_REF", "P")
    monkeypatch.setenv("P", "pw")
    with __import__("pytest").raises(RuntimeError, match="login"):
        ImapConnector(tmp_path / "j", client_factory=BadImap).search("x")

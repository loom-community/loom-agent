from loom_agent.connectors.imap import ImapConnector


class FakeImap:
    def __init__(self, host): self.host = host; self.logged_out = False; self.search_query = None
    def login(self, user, password): assert user == "alice" and password == "pw"
    def select(self, mailbox, readonly=True): assert readonly and mailbox == "INBOX"; return "OK", [b"1"]
    def search(self, _charset, query): self.search_query = query; assert query in {"budget", "UNSEEN"}; return "OK", [b"1 2"]
    def logout(self): self.logged_out = True


def test_imap_manifest_credentials_and_external_citations(tmp_path, monkeypatch):
    monkeypatch.setenv("LOOM_IMAP_HOST", "fake.example")
    monkeypatch.setenv("LOOM_IMAP_USER", "alice")
    monkeypatch.setenv("LOOM_IMAP_PASSWORD_REF", "TEST_IMAP_PASSWORD")
    monkeypatch.setenv("TEST_IMAP_PASSWORD", "pw")
    fake = None
    def factory(host):
        nonlocal fake
        fake = FakeImap(host)
        return fake
    connector = ImapConnector(tmp_path / "journal.jsonl", client_factory=factory)
    assert connector.manifest().enabled is False
    rows = connector.search("budget")
    assert len(rows) == 2 and rows[0].external
    assert rows[0].citation.startswith("imap:INBOX:")
    assert rows[0].summary.startswith("message id only:")
    assert fake.logged_out is True
    assert connector.journal.verify()


def test_imap_send_is_draft_only_and_no_secret_persistence(tmp_path, monkeypatch):
    monkeypatch.setenv("LOOM_IMAP_HOST", "fake.example")
    monkeypatch.setenv("LOOM_IMAP_USER", "alice")
    monkeypatch.setenv("LOOM_IMAP_PASSWORD_REF", "TEST_IMAP_PASSWORD")
    draft = ImapConnector(tmp_path / "journal.jsonl").draft_message("bob@example", "Hi", "hello")
    assert draft.effect == "propose" and draft.approval_required
    assert "bob@example" not in draft.plan_hash
    assert "hello" not in draft.plan_hash
    assert "bob@example" not in (tmp_path / "journal.jsonl").read_text()

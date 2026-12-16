from pathlib import Path
from types import SimpleNamespace

from loom_agent.journal import Journal
from loom_agent.sources import collect


def cfg():
    return SimpleNamespace(sources={"local_files": False, "ics": False, "web_search": False}, data_dir=Path("."), local_files=[], ics=[], web_search_query="", max_file_bytes=100, ics_future_days=1, web_search_max_results=1)


def test_disabled_sources_are_journaled_and_journal_none_is_safe(tmp_path):
    journal = Journal(tmp_path / "journal.jsonl")
    collect(cfg(), journal=journal)
    assert {r["payload"]["source"] for r in journal.records() if r["kind"] == "source_skipped"} >= {"local_files", "ics", "web_search", "feishu", "dingtalk", "imap"}
    collect(cfg(), journal=None)


def test_bad_connector_isolated_with_source_and_exception(tmp_path):
    class Broken:
        def list_calendar(self, **kwargs): raise AttributeError("secret detail")
    journal = Journal(tmp_path / "journal.jsonl")
    items, skipped = collect(cfg(), connectors={"feishu": Broken()}, journal=journal)
    assert items == [] and any("feishu" in x and "AttributeError" in x for x in skipped)
    assert any(r["kind"] == "source_failure" and r["payload"] == {"source": "feishu", "error": "AttributeError"} for r in journal.records())

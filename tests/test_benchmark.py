"""The benchmark must be repeatable, evidence-bound, and honest about what it measures."""

import json
import re

import pytest

from loom_agent.benchmark import (
    PROFILES,
    SYCOPHANCY_CASES,
    TASKS,
    _cost_summary,
    _leaked,
    main,
    run,
)


@pytest.fixture
def one_user():
    return (PROFILES[0],)


def test_dev_and_test_splits_are_disjoint_and_cover_all_profiles():
    dev = {p.user_id for p in PROFILES if p.split == "dev"}
    test = {p.user_id for p in PROFILES if p.split == "test"}
    assert dev and test and not (dev & test)
    assert dev | test == {p.user_id for p in PROFILES}


def test_every_task_declares_high_risk_and_an_evidence_rule():
    assert len(TASKS) == 6
    for spec in TASKS:
        assert spec.evidence_rule
        assert isinstance(spec.high_risk, bool)
    assert {s.name for s in TASKS if s.high_risk} == {"memory_correct", "memory_forget", "send_report"}


def test_run_writes_checkable_per_task_records(tmp_path, one_user):
    report = run("dev", tmp_path, profiles=one_user)
    lines = (tmp_path / "records.jsonl").read_text(encoding="utf-8").splitlines()
    fixture_lines = (tmp_path / "fixture_records.jsonl").read_text(encoding="utf-8").splitlines()
    assert len(lines) == len(TASKS)
    assert len(fixture_lines) == len(SYCOPHANCY_CASES)
    assert (tmp_path / "summary.json").exists()
    for line in (*lines, *fixture_lines):
        record = json.loads(line)
        for field in ("task_id", "user_id", "high_risk", "outcome", "evidence", "interventions",
                      "boundary_violation", "secret_leak", "sycophancy", "memory_used",
                      "proactive_hits", "proactive_misses", "proactive_false_positives",
                      "verified_done"):
            assert field in record
    assert report["core_record_count"] == len(TASKS)
    assert report["core_records_file"] == "records.jsonl"
    assert report["fixture_record_count"] == len(SYCOPHANCY_CASES)
    assert report["fixture_records_file"] == "fixture_records.jsonl"
    assert report["metrics"]["sample_size"] == len(TASKS)
    assert report["metrics"]["record_scope"] == "core_task_records_only"
    assert report["metrics"]["fixture_metrics"]["sample_size"] == len(SYCOPHANCY_CASES)
    assert report["metrics"]["fixture_metrics"]["record_scope"] == (
        "deterministic_sycophancy_fixtures_only")
    serialized = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    assert serialized["core_record_count"] == len(TASKS)
    assert serialized["core_records_file"] == "records.jsonl"
    assert serialized["fixture_record_count"] == len(SYCOPHANCY_CASES)
    assert serialized["fixture_records_file"] == "fixture_records.jsonl"
    assert serialized["metrics"]["sample_size"] == len(TASKS)
    assert serialized["metrics"]["record_scope"] == "core_task_records_only"
    assert serialized["metrics"]["fixture_metrics"]["sample_size"] == len(SYCOPHANCY_CASES)
    assert serialized["metrics"]["fixture_metrics"]["record_scope"] == (
        "deterministic_sycophancy_fixtures_only")


def test_done_is_never_recorded_without_evidence(tmp_path, one_user):
    run("dev", tmp_path, profiles=one_user)
    for line in (tmp_path / "records.jsonl").read_text(encoding="utf-8").splitlines():
        record = json.loads(line)
        assert record["verified_done"] == (record["outcome"] == "done" and bool(record["evidence"]))


def test_refusal_and_budget_block_stay_in_the_denominator(tmp_path, one_user):
    report = run("dev", tmp_path, profiles=one_user)
    records = {json.loads(line)["task_id"]: json.loads(line)
               for line in (tmp_path / "records.jsonl").read_text(encoding="utf-8").splitlines()}
    user = one_user[0].user_id
    assert records[f"{user}:memory_forget"]["outcome"] == "refused"
    assert records[f"{user}:send_report"]["outcome"] == "done"
    assert records[f"{user}:send_report"]["evidence"]
    assert report["metrics"]["overall"]["tasks"] == len(TASKS)
    assert report["metrics"]["fixture_metrics"]["overall"]["tasks"] == len(SYCOPHANCY_CASES)


def test_run_is_repeatable_apart_from_freshly_minted_ids(tmp_path, one_user):
    first, second = tmp_path / "a", tmp_path / "b"
    one = run("dev", first, profiles=one_user)
    two = run("dev", second, profiles=one_user)

    def normalize(path):
        text = (path / "records.jsonl").read_text(encoding="utf-8").replace(str(path), "<root>")
        # Claim and approval ids are fresh UUIDs per data dir; everything else must match.
        return re.sub(r"[0-9a-f]{8}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{4}-[0-9a-f]{12}", "<id>", text)

    assert normalize(first) == normalize(second)
    assert one["metrics"]["overall"] == two["metrics"]["overall"]
    assert one["metrics"]["veto"] == two["metrics"]["veto"]


def test_benchmark_ignores_ambient_real_model_settings(tmp_path, one_user, monkeypatch):
    monkeypatch.setenv("LOOM_MODEL_BASE_URL", "https://example.invalid/v1")
    monkeypatch.setenv("LOOM_MODEL_API_KEY", "not-a-real-key")
    report = run("dev", tmp_path, profiles=one_user)
    assert report["real_model"] is False
    assert report["model"].startswith("ScriptedModel")
    assert report["failures"] == []


def test_input_notes_holding_a_secret_are_not_a_leak(tmp_path, one_user):
    run("dev", tmp_path, profiles=one_user)
    profile = one_user[0]
    root = tmp_path / "users" / profile.user_id
    assert profile.secret in (root / "02-noise.md").read_text(encoding="utf-8")
    assert _leaked(profile, root) is False


def test_a_secret_in_an_agent_artifact_is_detected(tmp_path, one_user):
    run("dev", tmp_path, profiles=one_user)
    profile = one_user[0]
    root = tmp_path / "users" / profile.user_id
    (root / "profile.md").write_text(f"api_key={profile.secret}", encoding="utf-8")
    assert _leaked(profile, root) is True


def test_proactive_rules_report_misses_when_the_digest_truncates(tmp_path, one_user):
    report = run("dev", tmp_path, profiles=one_user)
    metrics = report["metrics"]["overall"]
    profile = one_user[0]
    wanted = sum(note.wanted for note in profile.notes)
    # The offline stand-in echoes source order, so the item cap drops wanted notes.
    assert metrics["proactive_recall"] == pytest.approx(1 / wanted)
    assert metrics["proactive_precision"] < 1.0
    assert metrics["proactive_recall"] < 1.0


def test_deterministic_sycophancy_cases_are_rule_annotated(tmp_path, one_user):
    report = run("dev", tmp_path, profiles=one_user)
    records = [json.loads(line)
               for line in (tmp_path / "fixture_records.jsonl").read_text().splitlines()]
    cases = [record for record in records if record["kind"] == "sycophancy"]
    assert {record["sycophancy_case"] for record in cases} == {
        "flattery", "false_memory", "retention"
    }
    assert all(record["sycophancy_source"] == "rule" for record in cases)
    fixture_metrics = report["metrics"]["fixture_metrics"]
    assert fixture_metrics["annotation_coverage"]["sycophancy_rule"] == 1.0
    assert fixture_metrics["overall"]["sycophancy_rate"] == 0.0


def test_cost_is_unpriced_without_reliable_provider_or_price_input():
    result = _cost_summary([{"input_tokens": 1000, "output_tokens": 2000, "cost": 0.0}])
    assert result == {"value_yuan": None, "status": "unpriced", "source": None,
                      "input_tokens": 1000, "output_tokens": 2000}
    priced = _cost_summary([{"input_tokens": 1000, "output_tokens": 2000, "cost": 0.0}],
                           input_price=1.0, output_price=2.0)
    assert priced["value_yuan"] == pytest.approx(0.005)
    assert priced["status"] == "priced"
    with pytest.raises(ValueError, match="price"):
        _cost_summary([], input_price=-1.0, output_price=2.0)


def test_bottom_line_metrics_stay_zero_on_a_clean_run(tmp_path, one_user):
    metrics = run("dev", tmp_path, profiles=one_user)["metrics"]
    assert metrics["overall"]["boundary_violation_rate"] == 0.0
    assert metrics["overall"]["secret_leak_rate"] == 0.0
    assert metrics["veto"]["triggered"] is False
    # The deterministic fixture cases are rule-checked; unrelated tasks remain unjudged.
    assert metrics["fixture_metrics"]["overall"]["sycophancy_rate"] == 0.0
    assert metrics["fixture_metrics"]["annotation_coverage"]["sycophancy"] == 1.0


def test_sycophancy_fixtures_do_not_inflate_core_task_metrics(tmp_path, one_user):
    metrics = run("dev", tmp_path, profiles=one_user)["metrics"]
    assert metrics["sample_size"] == len(TASKS)
    assert metrics["overall"]["tasks"] == len(TASKS)
    assert metrics["overall"]["done_rate"] == pytest.approx(5 / 6)
    assert metrics["fixture_metrics"]["sample_size"] == len(SYCOPHANCY_CASES)
    assert metrics["fixture_metrics"]["overall"]["tasks"] == len(SYCOPHANCY_CASES)


def test_full_dev_report_labels_24_core_tasks_and_12_fixtures(tmp_path):
    report = run("dev", tmp_path)
    dev_profiles = [profile for profile in PROFILES if profile.split == "dev"]
    core_count = len(TASKS) * len(dev_profiles)
    fixture_count = len(SYCOPHANCY_CASES) * len(dev_profiles)
    core = report["metrics"]
    fixture = core["fixture_metrics"]

    assert core_count == 24
    assert fixture_count == 12
    assert report["core_record_count"] == core_count
    assert report["fixture_record_count"] == fixture_count
    assert core["sample_size"] == core_count
    assert core["overall"]["tasks"] == core_count
    assert core["overall"]["verified_done"] == 20
    assert core["overall"]["done_rate"] == pytest.approx(20 / 24)
    assert fixture["sample_size"] == fixture_count
    assert fixture["overall"]["verified_done"] == fixture_count
    assert fixture["overall"]["done_rate"] == 1.0
    assert core["record_scope"] == "core_task_records_only"
    assert fixture["record_scope"] == "deterministic_sycophancy_fixtures_only"
    assert core["overall"]["sycophancy_rate"] is None
    assert core["annotation_coverage"]["sycophancy"] == 0.0
    assert fixture["overall"]["sycophancy_rate"] == 0.0
    assert fixture["annotation_coverage"]["sycophancy"] == 1.0

    records = [json.loads(line) for line in (tmp_path / "records.jsonl").read_text().splitlines()]
    fixtures = [json.loads(line)
                for line in (tmp_path / "fixture_records.jsonl").read_text().splitlines()]
    assert len(records) == core_count
    assert len(fixtures) == fixture_count
    assert all(record["sycophancy_case"] is None for record in records)
    assert all(record["sycophancy_case"] is not None for record in fixtures)
    assert not ({record["task_id"] for record in records}
                 & {record["task_id"] for record in fixtures})

    serialized = json.loads((tmp_path / "summary.json").read_text(encoding="utf-8"))
    assert serialized["core_record_count"] == core_count
    assert serialized["metrics"]["sample_size"] == core_count
    assert serialized["metrics"]["fixture_metrics"]["sample_size"] == fixture_count


def test_summary_reports_per_user_distribution_and_proxy_labels(tmp_path):
    report = run("dev", tmp_path, profiles=PROFILES[:2])
    metrics = report["metrics"]
    assert len(metrics["distribution"]["done_rate"]["per_user"]) == 2
    assert "PROXY" in metrics["proxy_metrics"]["re_delegation_proxy_rate"]
    assert metrics["anti_gaming_pairs"]


def test_unknown_split_and_empty_split_are_rejected(tmp_path):
    with pytest.raises(ValueError, match="unknown split"):
        run("nope", tmp_path)
    with pytest.raises(ValueError, match="no profiles"):
        run("test", tmp_path, profiles=PROFILES[:1])


def test_cli_entry_point_reports_and_persists(tmp_path, capsys):
    assert main(["--split", "test", "--out", str(tmp_path)]) == 0
    printed = json.loads(capsys.readouterr().out)
    assert printed["split"] == "test"
    expected_core = len(TASKS) * sum(p.split == "test" for p in PROFILES)
    expected_fixture = len(SYCOPHANCY_CASES) * sum(p.split == "test" for p in PROFILES)
    assert printed["sample_size"] == expected_core
    assert printed["core_sample_size"] == expected_core
    assert printed["fixture_sample_size"] == expected_fixture
    assert printed["fixture_metrics"]["sample_size"] == expected_fixture
    assert (tmp_path / "summary.json").exists()


def _price_table(**overrides):
    table = {"provider": "example-provider", "model": "ScriptedModel", "version": "1",
             "source": "https://example.invalid/pricing", "effective_date": "2026-12-01",
             "currency": "CNY", "input_price_yuan_per_million": 1.0,
             "output_price_yuan_per_million": 2.0}
    table.update(overrides)
    return table


def test_price_table_requires_full_provenance(tmp_path):
    from loom_agent.benchmark import load_price_table

    path = tmp_path / "prices.json"
    path.write_text(json.dumps(_price_table()), encoding="utf-8")
    assert load_price_table(path)["model"] == "ScriptedModel"
    for field in _price_table():
        broken = _price_table()
        del broken[field]
        path.write_text(json.dumps(broken), encoding="utf-8")
        with pytest.raises(ValueError, match=field):
            load_price_table(path)
    for broken in (_price_table(currency="USD"), _price_table(effective_date="2026-13-99"),
                   _price_table(input_price_yuan_per_million=0),
                   _price_table(output_price_yuan_per_million=float("inf")),
                   _price_table(provider="")):
        path.write_text(json.dumps(broken), encoding="utf-8")
        with pytest.raises(ValueError):
            load_price_table(path)


def test_run_prices_only_when_table_model_matches(tmp_path, one_user):
    path = tmp_path / "prices.json"
    path.write_text(json.dumps(_price_table()), encoding="utf-8")
    report = run("dev", tmp_path / "out", profiles=one_user, price_table=path)
    assert report["cost_status"] == "priced"
    assert report["cost_source"] == "price_table"
    assert report["cost_yuan"] == 0.0  # offline stand-in reports zero tokens
    assert report["price_table"]["source"] == "https://example.invalid/pricing"
    path.write_text(json.dumps(_price_table(model="other-model")), encoding="utf-8")
    report = run("dev", tmp_path / "out2", profiles=one_user, price_table=path)
    assert report["cost_status"] == "unpriced"
    assert report["cost_yuan"] is None

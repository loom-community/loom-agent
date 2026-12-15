import pytest

from loom_agent.connectors.relay import DeviceBridge, RouteOnlyRelay


def test_route_only_never_persists_frame_content(tmp_path):
    relay = RouteOnlyRelay(tmp_path / "route.json")
    relay.pair("acct", "phone")
    relay.pair("acct", "desktop")
    frame = {"type": "message", "from": "phone", "to": "desktop", "body": {"text": "secret body"}}
    routed = relay.route("acct", "phone", "desktop", frame)
    assert routed["body"]["text"] == "secret body"
    raw = (tmp_path / "route.json").read_text()
    assert "secret body" not in raw and "body" not in raw
    assert "secret body" not in relay.journal.path.read_text()
    assert relay.metadata("acct")[0]["payload_sha256"]


def test_revocation_immediately_invalidates_device(tmp_path):
    relay = RouteOnlyRelay(tmp_path / "route.json")
    relay.pair("acct", "phone")
    relay.revoke("acct", "phone")
    with pytest.raises(PermissionError, match="revoked"):
        relay.route("acct", "phone", "desktop", {"type": "ping"})


def test_single_device_runs_without_relay():
    bridge = DeviceBridge("phone", relay=None)
    response = bridge.handle({"kind": "sms.search", "query": "meeting"},
                             result=[{"id": "s1", "text": "meeting at 3"}])
    assert response["type"] == "device.result"
    assert response["provenance"]["device"] == "phone"
    assert response["content_external"] is True


def test_device_bridge_readonly_frames_quarantine_and_journal(tmp_path):
    relay = RouteOnlyRelay(tmp_path / "route.json")
    relay.pair("acct", "phone")
    bridge = DeviceBridge("phone", relay=relay, account_id="acct")
    frame = bridge.handle({"kind": "contacts.search", "query": "Alice"},
                          result=[{"name": "Alice", "phone": "masked"}])
    assert frame["type"] == "device.result"
    assert frame["content_external"] is True
    assert any(record["kind"] == "device_bridge_result" for record in relay.journal.records())
    assert relay.journal.verify()


def test_device_bridge_rejects_write_kinds(tmp_path):
    bridge = DeviceBridge("phone", relay=None)
    with pytest.raises(PermissionError, match="read-only"):
        bridge.handle({"kind": "sms.send", "text": "do not send"}, result=[])


def test_revoked_target_is_rejected_and_journaled(tmp_path):
    relay = RouteOnlyRelay(tmp_path / "route.json")
    relay.pair("acct", "phone")
    relay.pair("acct", "desktop")
    relay.revoke("acct", "desktop")
    with pytest.raises(PermissionError, match="revoked"):
        relay.route("acct", "phone", "desktop", {"type": "ping"})
    assert any(r["kind"] == "relay_route_denied" for r in relay.journal.records())


def test_unknown_frame_type_is_rejected_without_journal_content(tmp_path):
    relay = RouteOnlyRelay(tmp_path / "route.json")
    relay.pair("acct", "phone")
    relay.pair("acct", "desktop")
    with pytest.raises(ValueError, match="frame type"):
        relay.route("acct", "phone", "desktop", {"type": "unknown", "body": "secret"})
    assert "secret" not in relay.journal.path.read_text()


def test_sensitive_frame_body_never_enters_journal_or_state(tmp_path):
    relay = RouteOnlyRelay(tmp_path / "route.json")
    relay.pair("acct", "phone")
    relay.pair("acct", "desktop")
    sensitive = "TOP-SECRET-ROUTE-BODY"
    relay.route("acct", "phone", "desktop", {"type": "event", "body": {"text": sensitive}})
    assert sensitive not in relay.journal.path.read_text()
    assert sensitive not in tmp_path.joinpath("route.json").read_text()


def test_denial_does_not_leak_sensitive_identifiers(tmp_path):
    relay = RouteOnlyRelay(tmp_path / "route.json")
    relay.pair("acct", "phone")
    sensitive_target = "TOP-SECRET-TARGET"
    with pytest.raises(PermissionError):
        relay.route("acct", "phone", sensitive_target, {"type": "ping"})
    assert sensitive_target not in relay.journal.path.read_text()
    assert any(r["kind"] == "relay_route_denied" for r in relay.journal.records())


def test_runtime_target_must_be_registered_and_not_revoked(tmp_path):
    relay = RouteOnlyRelay(tmp_path / "route.json")
    relay.pair("acct", "phone")
    bridge = DeviceBridge("phone", relay=relay, account_id="acct")
    relay.revoke("acct", "runtime")
    with pytest.raises(PermissionError, match="revoked"):
        bridge.handle({"kind": "sms.search", "query": "meeting"}, result=[])


def test_successful_route_journal_hides_identifiers(tmp_path):
    relay = RouteOnlyRelay(tmp_path / "route.json")
    relay.pair("acct", "phone")
    relay.pair("acct", "desktop")
    relay.route("acct", "phone", "desktop", {"type": "ping"})
    raw = relay.journal.path.read_text()
    assert "phone" not in raw and "desktop" not in raw and "acct" not in raw


def test_revoked_runtime_is_not_resurrected_by_new_bridge(tmp_path):
    relay = RouteOnlyRelay(tmp_path / "route.json")
    relay.pair("acct", "phone")
    relay.pair("acct", "runtime")
    relay.revoke("acct", "runtime")
    restarted = RouteOnlyRelay(tmp_path / "route.json")
    bridge = DeviceBridge("phone", relay=restarted, account_id="acct")
    with pytest.raises(PermissionError, match="revoked"):
        bridge.handle({"kind": "sms.search", "query": "meeting"}, result=[])

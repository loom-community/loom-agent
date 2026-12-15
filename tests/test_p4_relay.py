
import pytest

from loom_agent.connectors.relay import DeviceBridge, RouteOnlyRelay


def test_route_only_never_persists_frame_content(tmp_path):
    relay = RouteOnlyRelay(tmp_path / "route.json")
    relay.pair("acct", "phone")
    frame = {"type": "message", "from": "phone", "to": "desktop", "body": {"text": "secret body"}}
    routed = relay.route("acct", "phone", "desktop", frame)
    assert routed["body"]["text"] == "secret body"
    raw = (tmp_path / "route.json").read_text()
    assert "secret body" not in raw and "body" not in raw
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

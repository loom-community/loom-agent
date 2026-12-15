# P4 relay audit and route-only boundary

Audit scope: `clients/loom-agent/cloud/nanomuse_cloud/db.py`, `sync.py`, `hub.py`, and
`service.py` at the imported base. This report records the existing relay surface before the
new route-only layer is selected.

## Existing content-bearing storage

- `samples.request` / `samples.response`: JSON request messages and assistant reply text.
- `account_docs.content`: account SOUL/USER/MEMORY/IDENTITY/AGENTS Markdown content.
- `sync_conversations.title` and `sync_messages.text`: conversation titles and user/assistant
  text. `sync_messages.attachments` stores attachment names, MIME types, and sizes, not file
  bytes, but names can still reveal content.
- `profiles.body` / `profiles.face`: persona/profile fields and face data.
- `turns.request` / `turns.response`: packed request and response bodies; `blobs` stores media
  bytes referenced by turns and profiles.
- `account_providers.payload_enc`: encrypted provider configuration payload, not message text,
  but still account-sensitive state.
- `client_events.data`: telemetry data; the current contract says codes/numbers/booleans, but
  callers must keep free-form content out of it.

The existing `hub.py` frame contract forwards `call.args`, `result.body`, and `event.body`.
Those frames are transient in the current hub, but the relay API and sync/database paths above
are separate content stores and cannot be described as route-only merely because the hub does
not persist every frame.

## Route-only implementation

`loom_agent.connectors.relay.RouteOnlyRelay` is a separate opt-in layer. It persists only:

- account/device pairing and revocation state;
- journal routing metadata: hashes of account, sender, and target, a SHA-256 of the complete
  frame payload, and a SHA-256 of the whitelisted frame type.

It returns the original frame to the caller for in-memory delivery but never writes `body`,
`args`, message text, memory content, file content, or attachment bytes to its state file or
journal. Frame types are restricted to `ping`, `message`, `event`, `device.result`, `result`,
and `call`; unknown types are rejected before routing. Revocation is checked for both sender
and target before every route and takes effect immediately. The runtime target is registered
like any other device and is not a revocation bypass. A device can use
`DeviceBridge(..., relay=None)` without a relay.

## Android device bridge protocol

`DeviceBridge` is protocol-only Python. It accepts read-only request kinds
`sms.search`, `contacts.search`, and `notifications.list`; write/send kinds are rejected.
Responses carry `content_external=True`, device provenance, request kind/query provenance, and
journal evidence when routed. No Android native source is changed. External content remains
quarantined by the governance memory policy and is never automatically promoted to memory.

## Verification

```text
.venv/bin/pytest -q tests/test_p4_relay.py
12 passed
.venv/bin/pytest -q
125 passed
```

The route-only tests assert that neither state nor journal contains sensitive frame bodies or
raw identifiers. Pair/revoke and routed/denied metadata use hashes. Runtime is registered like
other devices and is not resurrected after persisted revocation. Revocation and read-only bridge
tests assert immediate denial. This phase does not contact a real tenant or send messages.

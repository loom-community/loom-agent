# Mobile approval design (P6 preparation)

## Data flow

```text
loom-agent kernel ApprovalCard
  -> route-only relay (metadata + payload hash only)
  -> Web/mobile inbox
  -> approval API with approval_id + plan_hash
```

The push payload contains only `approval_id`, a short non-sensitive goal/effect summary, status,
expiry, and budget/kill-switch indicators. It never contains raw tool parameters, message bodies,
file contents, credentials, or attachments. The client fetches the card by id over the authenticated
API and renders the hash, effect, remaining money/reach, expiry countdown, and pause state.

## Contract

```json
{"type":"approval", "approval_id":"…", "plan_hash":"…", "summary":"…",
 "effect":"write", "status":"pending", "expires_at":"…",
 "budget":{"money_remaining":4.5,"reach_remaining":2}, "kill_switch":false}
```

Actions are `approve(approval_id, plan_hash)`, `reject(approval_id, plan_hash)`, and
`re-review(approval_id, new_plan_hash)`. The server rechecks the hash, status, and `expires_at` for
every action; an expired card cannot be approved. This reuses the kernel's existing approval gates.

Current implementation boundary: the Web client maps the existing runtime `ApprovalEvent` shape
fail-closed and calls the existing approval endpoint with an independent `plan_hash` field. The
runtime endpoint remains authoritative for status, expiry, and hash checks. A dedicated re-review
HTTP route and id-scoped card fetch are not yet exposed by the imported server; the client does
not pretend they exist and renders cards only from authenticated event data already delivered to
the account. The next server integration must add `GET /api/approvals/{id}` (account-scoped) and
`POST /api/approvals/{id}/re-review` before those actions are enabled. Until then, re-review is a
documented unavailable action, not a silent fallback.

## UI boundary

The responsive Web client is the first mobile surface; Android native code is unchanged. Cards are
single-column on narrow viewports and show effect, plan summary, parameter hash, budget remainder,
expiry countdown, and kill-switch pause. No real push credentials or tenants are used in this
preparation phase. The 14-day experiment remains unstarted.

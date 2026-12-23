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
runtime endpoint remains authoritative for status, expiry, and hash checks. The imported server now
exposes both routes: `GET /api/approvals/{approval_id}`
(`clients/loom-agent/nanomuse/server/api.py:735`) returns the account-scoped card, and
`POST /api/approvals/{approval_id}/re-review`
(`clients/loom-agent/nanomuse/server/api.py:748`) requires a changed `plan_hash`, derives the new
hash server-side, chains the fresh card to the original wait, and records `approval_re_review`. The
decide route rechecks the supplied `plan_hash` and denies a mismatch with
`approval_hash_mismatch_denied`. `tests/test_mobile_approval_server_contract.py` pins these routes,
and the WebUI behaviour tests cover card chaining, expiry inheritance, and timeout cleanup; those
tests skip when the imported client runtime is not installed.

## UI boundary

The responsive Web client is the first mobile surface; Android native code is unchanged. Cards are
single-column on narrow viewports and show effect, plan summary, parameter hash, budget remainder,
expiry countdown, and kill-switch pause. No real push credentials or tenants are used in this
preparation phase. The 14-day experiment remains unstarted.

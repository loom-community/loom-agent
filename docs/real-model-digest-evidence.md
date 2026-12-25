# Real-model digest evidence

No real-model endpoint was run in this verification pass. The environment did not contain
`LOOM_MODEL_BASE_URL`, `LOOM_MODEL_API_KEY`, or `OPENAI_API_KEY`. The digest was therefore
verified only with the deterministic `ScriptedModel` path. No key was requested, persisted,
logged, or committed. To close this evidence item, the operator must provide an endpoint and
inject the key through the environment for one manual run, then redact the output before adding
the run evidence here.

## 2026-12-25 run on loom-runtime 0.0.12

A one-off real-model digest smoke ran with `loom-runtime==0.0.12` (PyPI, per `uv.lock`).
`LOOM_MODEL_BASE_URL`, `LOOM_MODEL`, and `LOOM_MODEL_API_KEY` were injected only through the
operator's login-shell environment; no key or endpoint was printed, persisted, or committed.
The run used a temporary `LOOM_AGENT_DATA_DIR` with a single `local_files` note. Redacted result:

```json
{
  "date": "2026-12-25",
  "status": "success",
  "item_count": 1,
  "skipped": ["ics disabled", "web_search disabled"],
  "usage": {"input_tokens": 104, "output_tokens": 190, "cost": 0.0}
}
```

Usage accounting is normal for 0.0.12: token counts come from the provider's usage payload;
`cost` defaults to `0.0` when the provider does not report a cost. `budget` afterwards reported
`{"money": 0.0, "reach": 1, "approvals": 0, "digest_items": 1}` against the default limits, and
`journal verify` printed `OK`. The temporary data directory was discarded after the run.

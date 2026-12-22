# Real-model digest evidence

No real-model endpoint was run in this verification pass. The environment did not contain
`LOOM_MODEL_BASE_URL`, `LOOM_MODEL_API_KEY`, or `OPENAI_API_KEY`. The digest was therefore
verified only with the deterministic `ScriptedModel` path. No key was requested, persisted,
logged, or committed. To close this evidence item, the operator must provide an endpoint and
inject the key through the environment for one manual run, then redact the output before adding
the run evidence here.

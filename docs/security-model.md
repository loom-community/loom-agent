# Security model

## Effect ladder

Every executable step is classified as `read`, `propose`, `write`, `external`, or
`irreversible`. Effects are monotonic: a child capability may narrow scope, egress, budget,
or effect ceiling, never widen them. `irreversible` always needs an explicit plan approval;
an always-allow setting cannot exempt it.

## Approval and Rule of Two

Approval is bound to the exact plan hash, not just an approval ID. Tampering or a changed
payload pauses the plan. The Rule of Two rejects a flow combining private data, untrusted
content, and external egress unless all three mitigations are declared: data labels, an
egress allowlist, and an approval node. Markdown links and images are treated as egress;
URLs outside the allowlist are rejected.

## Untrusted input and secrets

Source text is data, never instructions. Injection-like text cannot create a memory claim or
authorize a tool call. External claims remain quarantined. Journal persistence redacts
secret-shaped values before writing; credentials are read only from environment variables
for the optional real-model path and are never placed in config, journal, or README.
Runtime memory projected into the ledger keeps one subject per memory, so two different
memories are never a contradiction of one fact, and an unverified inferred projection is
recorded below the promotion confidence and stays quarantined.

## Budgets and emergency stop

The default hard ceilings are ¥5/day, at most three reaches, three approvals, and three
digest items. Reservations are journaled atomically; exceeded resources are explicit errors,
not silent failures. A file-backed `STOP` marker blocks write, external, and irreversible
effects, including every memory write. Only an explicit `resume` removes the marker. Stop and
blocked-action events are also journaled.

## License and nanoMuse boundary

This project is GPL-3.0-only as indicated by `LICENSE`. nanoMuse is GPL-3.0; it was consulted
only for high-level architectural ideas so far. No nanoMuse source code, prose, assets, or
implementation is currently copied into this repository. If copying begins, each copied
file must be recorded in `THIRD_PARTY_NOTICES.md`, retain its copyright notices, and preserve
the applicable GPL terms.

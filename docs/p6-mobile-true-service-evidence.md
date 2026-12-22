# P6 mobile evidence

The local nanoMuse service was started on `0.0.0.0:<port>` and reported ready. The LAN
address and port are intentionally omitted from committed evidence; the operator supplies them
at runtime.

The following PNGs are 390px Playwright captures from the real local service URL. They are
browser evidence, explicitly not real-phone evidence. The current service had no real approval
model event, so these captures document the live shell rather than claiming that pending,
expired, or kill-switch card states were exercised:

- `artifacts/p6-pending-390x844.png`
- `artifacts/p6-expired-390x844.png`
- `artifacts/p6-kill-switch-390x844.png`

Real-phone validation remains pending until the user opens the operator-provided LAN address on
iPhone. No real push credentials, real model key, or tenant data were used.

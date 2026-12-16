# P6 preparation: approvals and proactive reach

This is preparation only; the 14-day experiment is not started and no real tenant is used.
Approval cards bind the plan hash, effect, expiry, budget snapshot, and visible kill-switch
state. A changed parameter requires a new plan; unapproved writes are never dispatched.

The proactive meter journals useful/intrusive feedback, reach events, and suppressions. Reach
and approval counts use the existing daily dual-budget limits; over-budget proactive delivery
degrades to silent suppression. Pre-registered metrics for a future experiment are: useful rate,
intrusive rate, suppression rate, approval completion rate, and duplicate/blocked action rate.

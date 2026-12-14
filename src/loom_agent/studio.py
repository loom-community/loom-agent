"""Offline snapshot of the CLI approval journal."""

from html import escape
from shlex import join

from .approvals import Approval, ApprovalStore
from .journal import canonical


def _receipt(approval: Approval) -> str:
    plan = approval.plan
    steps = ''.join(
        f'<li><strong>{escape(step.description)}</strong> · {escape(step.effect)} · ¥{step.cost:g}'
        f'<pre>{escape(canonical(step.payload))}</pre></li>' for step in plan.steps
    )
    commands = ''
    if approval.status == 'pending':
        prefix = ['loom-agent', 'approvals']
        approve = join([*prefix, 'approve', approval.approval_id, approval.plan_hash])
        reject = join([*prefix, 'reject', approval.approval_id])
        commands = f'<h3>Decide in the CLI</h3><pre>{escape(approve)}\n{escape(reject)}</pre>'
    return (
        f'<article><h2>{escape(plan.goal)}</h2><dl>'
        f'<dt>Status</dt><dd>{escape(approval.status)}</dd>'
        f'<dt>Approval ID</dt><dd>{escape(approval.approval_id)}</dd>'
        f'<dt>Plan hash</dt><dd><code>{escape(approval.plan_hash)}</code></dd></dl>'
        f'<h3>Diff summary</h3><p>{escape(plan.diff_summary)}</p>'
        f'<h3>Planned steps</h3><ol>{steps}</ol>{commands}</article>'
    )


def render_inbox(store: ApprovalStore) -> str:
    """Render current receipts as static HTML suitable for CLI stdout."""
    receipts = ''.join(_receipt(approval) for approval in store.list())
    return f'''<!doctype html>
<html lang="en"><head><meta charset="utf-8">
<meta http-equiv="Content-Security-Policy" content="default-src 'none'; style-src 'unsafe-inline'; form-action 'none'; base-uri 'none'">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>Approval inbox</title>
<style>
:root {{color-scheme:light dark; font-family:Inter,system-ui,sans-serif}}
body {{max-width:60rem; margin:2rem auto; padding:0 1rem; line-height:1.5}}
article {{border-top:1px solid currentColor; margin-top:1.5rem; overflow-wrap:anywhere}}
pre {{white-space:pre-wrap}} dt {{font-weight:bold}}
</style></head><body><main><h1>Approval inbox</h1>
<p>Local journal snapshot. Run the inbox command again to see new decisions.</p>
{receipts or '<p>No approval plans.</p>'}</main></body></html>'''

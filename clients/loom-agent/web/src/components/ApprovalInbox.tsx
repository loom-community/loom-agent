import { approvalAction, renderApprovalCard, type MobileApprovalPayload } from "../approvals";

export function ApprovalInbox({ cards, onAction }: { cards: MobileApprovalPayload[]; onAction?: (action: ReturnType<typeof approvalAction>) => void }) {
  return <section aria-label="Approvals" className="grid gap-3 p-3 sm:p-6 max-w-xl mx-auto">
    {cards.length === 0 ? <p className="text-muted">No approvals waiting.</p> : cards.map((card) => {
      const actionable = card.status === "pending" && !card.kill_switch && Date.parse(card.expires_at) > Date.now();
      return <div key={card.approval_id} className="rounded-3xl border border-border bg-surface p-4 shadow-sm">
        <div dangerouslySetInnerHTML={{ __html: renderApprovalCard(card) }} />
        {actionable && <div className="mt-3 flex gap-2">
          <button className="rounded-full bg-accent px-4 py-2 text-sm" onClick={() => onAction?.(approvalAction(card, "approve"))}>Approve</button>
          <button className="rounded-full border border-border px-4 py-2 text-sm" onClick={() => onAction?.(approvalAction(card, "reject"))}>Reject</button>
        </div>}
      </div>;
    })}
  </section>;
}

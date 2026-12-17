export type MobileApprovalPayload = {
  type: "approval";
  approval_id: string;
  plan_hash: string;
  summary: string;
  effect: string;
  status: "pending" | "approved" | "rejected" | "expired" | "paused";
  expires_at: string;
  budget: { money_remaining: number; reach_remaining: number };
  kill_switch: boolean;
};

export function approvalAction(card: MobileApprovalPayload, action: "approve" | "reject") {
  if (card.status !== "pending" || card.kill_switch || Date.parse(card.expires_at) <= Date.now()) {
    throw new Error("approval card is not actionable");
  }
  return { action, approval_id: card.approval_id, plan_hash: card.plan_hash };
}

export function renderApprovalCard(card: MobileApprovalPayload): string {
  const expired = Date.parse(card.expires_at) <= Date.now();
  const safe = (value: string) => value.replace(/[&<>\"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", "\"": "&quot;", "'": "&#39;" }[c]!));
  return `<article class="approval-card ${expired || card.kill_switch ? "paused" : ""}"><h2>${safe(card.summary)}</h2><p>Effect: ${safe(card.effect)}</p><code>${safe(card.plan_hash)}</code><p>Money ${card.budget.money_remaining} · Reach ${card.budget.reach_remaining}</p><p>${expired ? "Expired" : card.kill_switch ? "Paused by kill switch" : safe(card.expires_at)}</p></article>`;
}

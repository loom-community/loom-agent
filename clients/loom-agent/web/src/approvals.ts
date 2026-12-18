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

import type { ApprovalEvent } from "./types";

export function mapApprovalEvent(event: ApprovalEvent): MobileApprovalPayload | null {
  const planHash = typeof event.args?.plan_hash === "string" ? event.args.plan_hash : undefined;
  const expiresAt = typeof event.args?.expires_at === "string" ? event.args.expires_at : undefined;
  if (!event.id || !event.summary || !planHash || !expiresAt) return null;
  return { type: "approval", approval_id: event.id, plan_hash: planHash, summary: event.summary,
    effect: event.risk, status: event.status === "denied" ? "rejected" : event.status,
    expires_at: expiresAt, budget: { money_remaining: Number(event.args?.money_remaining ?? 0), reach_remaining: Number(event.args?.reach_remaining ?? 0) }, kill_switch: Boolean(event.args?.kill_switch) };
}

export function approvalAction(card: MobileApprovalPayload, action: "approve" | "reject") {
  if (card.status !== "pending" || card.kill_switch || Date.parse(card.expires_at) <= Date.now()) {
    throw new Error("approval card is not actionable");
  }
  return { action, approval_id: card.approval_id, plan_hash: card.plan_hash };
}

export function reReviewAction(card: MobileApprovalPayload, newPlanHash: string) {
  if (!newPlanHash || newPlanHash === card.plan_hash) throw new Error("new plan hash required");
  return { action: "re-review" as const, approval_id: card.approval_id, old_plan_hash: card.plan_hash, plan_hash: newPlanHash };
}

export function renderApprovalCard(card: MobileApprovalPayload): string {
  const expired = Date.parse(card.expires_at) <= Date.now();
  const safe = (value: string) => value.replace(/[&<>\"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", "\"": "&quot;", "'": "&#39;" }[c]!));
  return `<article class="approval-card ${expired || card.kill_switch ? "paused" : ""}"><h2>${safe(card.summary)}</h2><p>Effect: ${safe(card.effect)}</p><code>${safe(card.plan_hash)}</code><p>Money ${card.budget.money_remaining} · Reach ${card.budget.reach_remaining}</p><p>${expired ? "Expired" : card.kill_switch ? "Paused by kill switch" : safe(card.expires_at)}</p></article>`;
}

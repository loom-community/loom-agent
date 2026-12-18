import { describe, expect, it } from "vitest";
import { approvalAction, mapApprovalEvent, renderApprovalCard, type MobileApprovalPayload } from "./approvals";

const card: MobileApprovalPayload = { type: "approval", approval_id: "a1", plan_hash: "hash", summary: "Notify", effect: "external", status: "pending", expires_at: new Date(Date.now() + 60_000).toISOString(), budget: { money_remaining: 4, reach_remaining: 2 }, kill_switch: false };

describe("mobile approval contract", () => {
  it("maps real ApprovalEvent shape and sends only id/hash", () => {
    const mapped = mapApprovalEvent({ id: "a1", ts: "now", thread: "t", type: "approval", tool: "send", summary: "Notify", risk: "sensitive", reasons: [], warnings: [], args: { plan_hash: "hash", expires_at: card.expires_at, money_remaining: 4, reach_remaining: 2, kill_switch: false }, status: "pending" });
    expect(mapped).not.toBeNull();
    expect(approvalAction(mapped!, "approve")).toEqual({ action: "approve", approval_id: "a1", plan_hash: "hash" });
  });
  it("fails closed when required fields are absent", () => expect(mapApprovalEvent({ id: "a1", ts: "now", thread: "t", type: "approval", tool: "send", summary: "", risk: "safe", reasons: [], warnings: [], args: {}, status: "pending" })).toBeNull());
  it("blocks expired and kill-switch cards", () => {
    expect(() => approvalAction({ ...card, expires_at: "2000-01-01T00:00:00Z" }, "approve")).toThrow();
    expect(() => approvalAction({ ...card, kill_switch: true }, "approve")).toThrow();
  });
  it("renders hash, effect and budgets", () => expect(renderApprovalCard(card)).toMatch(/external.*hash.*Money 4.*Reach 2/));
});

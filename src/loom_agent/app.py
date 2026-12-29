"""Personal application assembly with plan-bound execution gates."""

import asyncio

from loom.core.types import Action
from loom.workflow import NodeBase, Registry, StateField, WorkflowSpec

from .approvals import Approval, ApprovalStore, Plan, PlanStep
from .budget_ext import DualBudget
from .config import Config
from .journal import Journal
from .kill_switch import KillSwitch
from .memory import Memory
from .policy_ext import Effect, GrantStore, RuleOfTwo, check_effect, configure_tool, effect_policy


class PersonalApp:
    def __init__(self, config: Config):
        self.config = config
        root = config.data_dir
        self.journal = Journal(root / "journal.jsonl")
        self.memory = Memory(root / "memory.sqlite", self.journal, root / "profile.md")
        self.budget = DualBudget.from_config(config, self.journal)
        self.approvals = ApprovalStore(self.journal, self.budget)
        self.grants = GrantStore(self.journal)
        self.switch = KillSwitch(root, self.journal)
        self._tools = {}

    def register_tool(self, tool) -> None:
        self._tools[tool.name] = tool

    def propose(self, goal: str, cost: float = 0.0) -> Approval:
        return self.approvals.create(Plan(goal, (PlanStep(goal, "propose", cost),), "no mutation"))

    def propose_memory(self, action: str, claim_id: str, value: str | None = None) -> Approval:
        claim = self.memory.show(claim_id)
        if claim is None:
            raise KeyError(claim_id)
        if action == "confirm" and claim.source == "external":
            raise ValueError("external claims cannot be confirmed")
        payload = {"action": action, "claim_id": claim_id, "object": value}
        step = PlanStep(action + " memory", "irreversible" if action == "forget" else "write",
                        0, payload)
        return self.approvals.create(Plan(action + " memory " + claim_id, (step,),
                                          "memory " + action))

    def execute(self, approval_id: str) -> list[str]:
        approval = self.approvals.show(approval_id)
        if approval is None:
            raise KeyError(approval_id)
        if approval.status != "approved":
            raise PermissionError("approved plan required; terminal plans cannot be replayed")
        self.approvals.require_approved(approval.plan, approval_id)
        if approval.plan.hash != approval.plan_hash:
            self.approvals.transition(approval_id, "paused")
            raise PermissionError("plan hash mismatch; approval paused")
        for step in approval.plan.steps:
            self.switch.require(step.effect)
            check_effect(step.effect, approved=True)
        outputs: list[str] = []
        self.approvals.transition(approval_id, "executing")
        try:
            self.budget.reserve(money=sum(step.cost for step in approval.plan.steps))
            for step in approval.plan.steps:
                effect = Effect(step.effect)
                if effect is Effect.propose:
                    outputs.append(step.description)
                elif step.payload.get("action") in {"correct", "forget", "confirm"}:
                    check_effect(step.effect, approved=True)
                    self._execute_memory(step.payload)
                elif step.payload:
                    result = self._execute_tool(step, approval.plan)
                    outputs.append(str(result))
                else:
                    raise PermissionError("step has no registered executable payload")
                self.journal.append("plan_output", {"approval_id": approval_id,
                                                   "description": step.description,
                                                   "output": outputs[-1] if outputs else ""})
            self.approvals.transition(approval_id, "completed")
            return outputs
        except Exception as exc:
            self.approvals.transition(approval_id, "failed")
            self.journal.append("plan_failed", {"approval_id": approval_id, "error": type(exc).__name__})
            raise

    def _execute_memory(self, payload: dict) -> None:
        action, claim_id = payload["action"], payload["claim_id"]
        if action == "forget":
            self.memory.forget(claim_id)
        elif action == "correct":
            self.memory.correct(claim_id, payload["object"])
        elif action == "confirm":
            self.memory.confirm(claim_id)
        else:
            raise ValueError("unknown memory action")

    def _execute_tool(self, step: PlanStep, plan: Plan):
        payload = step.payload
        registered = payload["tool"]
        if isinstance(registered, str):
            registered = self._tools[registered]
        tool = configure_tool(registered, step.effect)
        args = tool.validate_args(payload.get("args", {}))
        action = Action(kind="tool", name=tool.name, args={**args, "side_effect": tool.side_effect})
        policy = effect_policy(step.effect)
        policy.approve(action)
        decision = policy.check(action)
        if decision == "deny":
            raise PermissionError("effect policy denied action")
        if tool.requires_approval or decision == "require_approval":
            check_effect(step.effect, approved=True)
        spec = WorkflowSpec(name="plan-step", entry="step",
                            state={"result": StateField(type="any")},
                            nodes=[NodeBase(id="step", type="skill",
                                            config={"tool": tool.name,
                                                    "args": {key: {"$const": value} for key, value in args.items()},
                                                    "approval": "always"}, writes=["result"])])
        registry = Registry()
        registry.register(tool.name, kind="tool", value=tool, side_effect=tool.side_effect)
        issues = spec.validate(registry).issues
        if issues:
            raise PermissionError("workflow validation denied plan step")
        RuleOfTwo().validate_spec(spec, registry=registry)
        return asyncio.run(tool.call(**args))

    def outputs(self, approval_id: str) -> list[str]:
        return [record["payload"]["output"] for record in self.journal.records()
                if record["kind"] == "plan_output" and record["payload"]["approval_id"] == approval_id]

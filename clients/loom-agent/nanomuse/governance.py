"""P2 bridge from the imported runtime into the loom-agent governance kernel."""
from __future__ import annotations

import hashlib
import json
import os
import tempfile
import uuid
from pathlib import Path
from typing import Any

try:
    from loom_agent import Effect, Plan, PlanStep
except ImportError as exc:  # runtime must be installed with the governance kernel
    raise ImportError("loom-agent governance kernel is required for P2 runtime injection") from exc

UNVERIFIED_INFERRED_CONFIDENCE = 0.6


class GovernanceBridge:
    """Plan/hash, budget, journal, kill-switch, and memory projection facade."""

    def __init__(self, app: Any, data_dir: Path):
        self.app = app
        self.journal = app.journal
        self.memory = app.memory
        self.budget = app.budget
        self.switch = app.switch
        self.approvals = app.approvals
        self.data_dir = Path(data_dir)
        self._approved_calls: set[tuple[str, str]] = set()
        self._standing_hashes: dict[tuple[str, str, str, str], str] = {}
        self._standing_path = self.data_dir / "governance-standing.json"
        self._load_standing()

    @classmethod
    def for_data_dir(cls, data_dir: Path) -> GovernanceBridge:
        from loom_agent import Config, PersonalApp

        kernel = PersonalApp(Config(data_dir=Path(data_dir)))
        return cls(kernel, Path(data_dir))

    @staticmethod
    def _hash(tool: str, args: dict[str, Any]) -> str:
        payload = json.dumps({"tool": tool, "args": args}, sort_keys=True, ensure_ascii=False, default=str)
        return hashlib.sha256(payload.encode()).hexdigest()

    def _load_standing(self) -> None:
        try:
            raw = json.loads(self._standing_path.read_text("utf-8"))
        except (OSError, ValueError):
            return
        if isinstance(raw, dict):
            self._standing_hashes = {tuple(json.loads(k)): v for k, v in raw.items()}

    def _save_standing(self) -> None:
        self.data_dir.mkdir(parents=True, exist_ok=True)
        payload = {json.dumps(list(k), ensure_ascii=False): v for k, v in self._standing_hashes.items()}
        with tempfile.NamedTemporaryFile("w", encoding="utf-8", dir=self.data_dir,
                                         prefix=".governance-standing.", suffix=".tmp", delete=False) as handle:
            json.dump(payload, handle, ensure_ascii=False, sort_keys=True)
            handle.flush()
            os.fsync(handle.fileno())
            temporary = Path(handle.name)
        temporary.replace(self._standing_path)

    def propose(self, tool: str, args: dict[str, Any], effect: Effect | str, cost: float = 0.0):
        plan = Plan(f"execute {tool}", (PlanStep(tool, Effect(effect).value, cost, {"tool": tool, "args": args}),),
                    f"parameters hash {self._hash(tool, args)}")
        return self.approvals.create(plan)

    def approve(self, approval_id: str, plan_hash: str) -> bool:
        ok = self.approvals.approve(approval_id, plan_hash)
        approval = self.approvals.show(approval_id)
        if approval:
            step = approval.plan.steps[0]
            self._approved_calls.add((step.payload["tool"], self._hash(step.payload["tool"], step.payload["args"])))
        return ok

    def approve_call(self, tool: str, args: dict[str, Any], effect: Effect | str) -> None:
        approval = self.propose(tool, args, effect)
        self.approve(approval.approval_id, approval.plan_hash)

    def authorize(self, tool: str, args: dict[str, Any], effect: Effect | str, cost: float = 0.0,
                  approved: bool = False, grant_scope: str | None = None,
                  auto: bool = False, target: str | None = None,
                  conversation_id: str | None = None) -> bool:
        effect = Effect(effect)
        self.switch.require(effect)
        if effect in {Effect.read, Effect.propose}:
            return True
        call_hash = self._hash(tool, args)
        standing = (grant_scope in {"once", "conversation", "session", "24h", "always"} or auto) and (
            effect is not Effect.irreversible
        )
        if standing:
            standing_key = (tool, grant_scope or "auto", target or "", conversation_id or "")
            prior = self._standing_hashes.get(standing_key)
            if prior is not None and prior != call_hash:
                self.journal.append("governance_denied", {"tool": tool, "effect": effect.value,
                                                            "parameters_hash": call_hash,
                                                            "reason": "standing grant parameter hash changed"})
                raise PermissionError("standing grant is bound to the approved parameter hash")
            self._standing_hashes[standing_key] = call_hash
            if grant_scope != "once":
                self._save_standing()
        if approved and not standing and (tool, call_hash) not in self._approved_calls:
            self.approve_call(tool, args, effect)
        if not standing and (tool, call_hash) not in self._approved_calls:
            self.journal.append("governance_denied", {"tool": tool, "effect": effect.value,
                                                        "parameters_hash": call_hash, "reason": "approval_required"})
            raise PermissionError("plan approval required or call already completed for effect and parameters hash")
        self.budget.reserve(money=cost, reach=1 if effect is Effect.external else 0)
        self.journal.append("governance_authorized", {"tool": tool, "effect": effect.value,
                                                        "parameters_hash": call_hash,
                                                        "grant_scope": grant_scope or "",
                                                        "auto": auto})
        if not standing:
            self._approved_calls.remove((tool, call_hash))
        elif grant_scope == "once":
            self._standing_hashes.pop(
                (tool, grant_scope, target or "", conversation_id or ""), None)
        return True

    def stop(self) -> None:
        self.switch.stop()

    def _map_runtime_id(self, runtime_id: str) -> str | None:
        for record in self.journal.records():
            if (record.get("kind") in {"memory_projection", "memory_projection_link"}
                    and record["payload"].get("runtime_id") == runtime_id):
                return record["payload"]["claim_id"]
        return None

    def memory_add(self, content: str, *, source: str = "runtime", runtime_id: str | None = None,
                   supersedes: str | None = None, trusted_explicit: bool = False,
                   confidence: float | None = None):
        claim_source = source if source in {"explicit", "inferred", "external"} else "inferred"
        if claim_source == "explicit" and not trusted_explicit:
            claim_source = "inferred"
        if confidence is None:
            confidence = UNVERIFIED_INFERRED_CONFIDENCE if claim_source == "inferred" else 1.0
        mapped_supersedes = None
        if supersedes is not None:
            mapped_supersedes = self._map_runtime_id(supersedes)
            if mapped_supersedes is None and self.memory.show(supersedes) is not None:
                mapped_supersedes = supersedes
            if mapped_supersedes is None:
                self.journal.append("supersedes_unmapped", {"runtime_id": supersedes})
        note_id = str(uuid.uuid4())
        claim_id = self.memory.add(f"note:{note_id}", "memory", content, source=claim_source,
                                   confidence=confidence, supersedes=mapped_supersedes,
                                   claim_id=note_id)
        claim = self.memory.show(claim_id)
        self.journal.append("memory_projection", {"claim_id": claim_id, "runtime_id": runtime_id or "",
                                                    "source": source,
                                                    "status": claim.status if claim else "unknown"})
        return claim

    def memory_confirm(self, memory_id: str) -> str:
        claim_id = self._map_runtime_id(memory_id) or memory_id
        confirmed = self.memory.confirm(claim_id)
        self.journal.append("memory_confirm", {"claim_id": confirmed, "runtime_id": memory_id})
        return confirmed

    def memory_forget(self, claim_id: str) -> None:
        self.switch.require(Effect.irreversible)
        for record in self.journal.records():
            if record.get("kind") in {"memory_projection", "memory_projection_link"} and record["payload"].get("runtime_id") == claim_id:
                claim_id = record["payload"]["claim_id"]
                break
        self.memory.forget(claim_id)
        self.journal.append("memory_forget", {"claim_id": claim_id})

    def link_projection(self, claim_id: str, runtime_id: str) -> None:
        self.journal.append("memory_projection_link", {"claim_id": claim_id, "runtime_id": runtime_id})

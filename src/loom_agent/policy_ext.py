"""M3 effect policy, persistent capability grants, and Rule of Two enforcement."""
from __future__ import annotations

import re
from collections.abc import Iterable
from contextlib import nullcontext
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import Enum
from typing import Any
from urllib.parse import urlsplit

from loom.core.policy import Policy
from loom.core.tools import Tool


class Effect(str, Enum):
    read = "read"
    propose = "propose"
    write = "write"
    external = "external"
    irreversible = "irreversible"

    def __new__(cls, value: str):
        obj = str.__new__(cls, value)
        obj._value_ = value
        return obj

    def __str__(self) -> str:
        return self.value

    @classmethod
    def rank(cls, value: Effect | str) -> int:
        return list(cls).index(cls(value))


def check_effect(effect: Effect | str, *, approved: bool = False,
                 untrusted: bool = False, always_allow: bool = False) -> bool:
    """Apply the monotonic effect gate used by tools and capability grants."""
    effect = Effect(effect)
    if effect is Effect.irreversible:
        if not approved:
            raise PermissionError("irreversible effects always require explicit approval")
        return True
    if untrusted and effect in (Effect.write, Effect.external):
        raise PermissionError("untrusted content cannot authorize write or external effects")
    if effect in (Effect.write, Effect.external) and not approved and not always_allow:
        raise PermissionError(f"{effect.value} effect requires approval")
    return True


class _EffectPolicy(Policy):
    def __init__(self, ceiling: Effect, always_allow: bool):
        super().__init__()
        self.ceiling, self.always_allow = ceiling, always_allow

    def check(self, action):
        try:
            requested = Effect(action.args.get("side_effect", Effect.read.value))
        except ValueError:
            return "deny"
        if Effect.rank(requested) > Effect.rank(self.ceiling):
            return "deny"
        if requested is Effect.irreversible:
            return "allow" if self._fingerprint(action) in self._approved else "deny"
        if requested in (Effect.write, Effect.external) and not self.always_allow:
            return "allow" if self._fingerprint(action) in self._approved else "require_approval"
        return "allow"


def effect_policy(effect: Effect | str, *, always_allow: bool = False) -> Policy:
    """Return a LOOM Policy whose tool decisions preserve effect approvals.

    Effects above the configured ceiling are denied. External tools return the
    runtime's real ``require_approval`` decision until that exact Action is
    approved; irreversible actions remain denied even with ``always_allow``.
    """
    ceiling = Effect(effect)
    return _EffectPolicy(ceiling, always_allow)


def configure_tool(tool: Tool | Any, effect: Effect | str | None = None,
                   *, always_allow: bool = False) -> Tool:
    """Attach the effect and real LOOM approval bit to a framework Tool."""
    side_effect = Effect(effect or getattr(tool, "side_effect", Effect.read))
    requires = side_effect is Effect.irreversible or (
        side_effect in (Effect.write, Effect.external) and not always_allow
    )
    if isinstance(tool, Tool):
        return Tool(name=tool.name, description=tool.description, function=tool.function,
                    side_effect=side_effect.value, requires_approval=requires,
                    idempotent=tool.idempotent, timeout_s=tool.timeout_s,
                    max_calls=tool.max_calls, concurrency=tool.concurrency, schema=tool.schema)
    if not callable(tool):
        raise TypeError("tool must be a LOOM Tool or callable")
    return Tool(name=getattr(tool, "__name__", "tool"), description=getattr(tool, "__doc__", "") or "",
                function=tool, side_effect=side_effect.value, requires_approval=requires)


@dataclass(frozen=True)
class CapabilityGrant:
    grant_id: str
    principal: str
    actor: str
    scope: tuple[str, ...]
    effect_ceiling: Effect
    egress_allowlist: tuple[str, ...]
    budget_cap: float
    expires_at: datetime
    revocable: bool = True
    revoked: bool = False
    used_cost: float = 0.0

    def decay(self, *, scope: Iterable[str] = (), effect_ceiling: Effect | str | None = None,
              egress_allowlist: Iterable[str] = ()) -> CapabilityGrant:
        child_scope = tuple(x for x in scope if x in self.scope)
        requested = Effect(effect_ceiling or self.effect_ceiling)
        ceiling = requested if Effect.rank(requested) <= Effect.rank(self.effect_ceiling) else self.effect_ceiling
        egress = tuple(x for x in egress_allowlist if x in self.egress_allowlist)
        return CapabilityGrant(self.grant_id + ":child", self.principal, self.actor, child_scope,
                               ceiling, egress, self.budget_cap, self.expires_at,
                               self.revocable, self.revoked, 0.0)

    def check(self, capability: str, effect: Effect | str, egress: str | None = None,
              *, unattended: bool = False, cost: float = 0.0) -> bool:
        now = datetime.now(self.expires_at.tzinfo or UTC)
        if self.revoked or now >= self.expires_at:
            raise PermissionError("capability grant expired or revoked")
        if capability not in self.scope or Effect.rank(effect) > Effect.rank(self.effect_ceiling):
            raise PermissionError("capability grant ceiling exceeded")
        if egress is not None and egress not in self.egress_allowlist:
            raise PermissionError("egress is not allowlisted")
        if unattended and Effect.rank(effect) >= Effect.rank(Effect.external):
            raise PermissionError("unattended authorization cannot grant external or higher effects")
        if self.used_cost + cost > self.budget_cap:
            raise PermissionError("capability grant budget exceeded")
        return True


class GrantStore:
    """Journal-backed grant issuance, use, decay and revocation."""

    def __init__(self, journal):
        self.journal = journal

    def _records(self):
        return list(self.journal.records())

    def _grant(self, grant_id: str) -> CapabilityGrant:
        issued = next((r["payload"] for r in self._records()
                       if r["kind"] == "grant_issued" and r["payload"].get("grant_id") == grant_id), None)
        if issued is None:
            raise PermissionError("unknown capability grant")
        grant = _grant_from_payload(issued)
        for record in self._records():
            payload = record["payload"]
            if payload.get("grant_id") != grant_id:
                continue
            if record["kind"] == "grant_revoked":
                grant = CapabilityGrant(**{**grant.__dict__, "revoked": True})
            elif record["kind"] == "grant_used":
                grant = CapabilityGrant(**{**grant.__dict__, "used_cost": grant.used_cost + float(payload.get("cost", 0))})
        return grant

    def issue(self, grant: CapabilityGrant | None = None, **kwargs) -> CapabilityGrant:
        if grant is None:
            grant = CapabilityGrant(kwargs["grant_id"], kwargs["principal"], kwargs["actor"],
                                    tuple(kwargs["scope"]), Effect(kwargs["effect_ceiling"]),
                                    tuple(kwargs.get("egress_allowlist", ())),
                                    float(kwargs.get("budget_cap", 0)), kwargs["expires_at"],
                                    bool(kwargs.get("revocable", True)))
        if any(r["kind"] == "grant_issued" and r["payload"].get("grant_id") == grant.grant_id for r in self._records()):
            raise ValueError("grant already exists")
        self.journal.append("grant_issued", _grant_payload(grant))
        return grant

    create = issue
    grant = issue

    def get(self, grant_id: str) -> CapabilityGrant:
        return self._grant(grant_id)

    def revoke(self, grant_id: str, *, actor: str | None = None) -> bool:
        grant = self._grant(grant_id)
        if not grant.revocable:
            raise PermissionError("grant is not revocable")
        self.journal.append("grant_revoked", {"grant_id": grant_id, "actor": actor or grant.actor})
        return True

    def use(self, grant_id: str, *, principal: str, actor: str, capability: str,
            effect: Effect | str, egress: str | None = None, cost: float = 0,
            unattended: bool = True) -> bool:
        lock = self.journal.locked() if hasattr(self.journal, "locked") else nullcontext()
        with lock:
            grant = self._grant(grant_id)
            if principal != grant.principal or actor != grant.actor:
                raise PermissionError("grant principal or actor mismatch")
            grant.check(capability, effect, egress, unattended=unattended, cost=cost)
            self.journal.append("grant_used", {"grant_id": grant_id, "principal": principal,
                                                "actor": actor, "capability": capability,
                                                "effect": Effect(effect).value, "egress": egress,
                                                "cost": cost, "unattended": unattended})
        return True


def _grant_payload(grant: CapabilityGrant) -> dict[str, Any]:
    return {"grant_id": grant.grant_id, "principal": grant.principal, "actor": grant.actor,
            "scope": list(grant.scope), "effect_ceiling": grant.effect_ceiling.value,
            "egress_allowlist": list(grant.egress_allowlist), "budget_cap": grant.budget_cap,
            "expires_at": grant.expires_at.isoformat(), "revocable": grant.revocable}


def _grant_from_payload(payload: dict[str, Any]) -> CapabilityGrant:
    return CapabilityGrant(payload["grant_id"], payload["principal"], payload["actor"],
                           tuple(payload["scope"]), Effect(payload["effect_ceiling"]),
                           tuple(payload.get("egress_allowlist", ())), float(payload["budget_cap"]),
                           datetime.fromisoformat(payload["expires_at"]), bool(payload.get("revocable", True)))


class RuleOfTwo:
    """Require independent labels, egress control and approval for risky flows."""

    def check(self, *, private_data: bool, untrusted_content: bool, external_egress: bool,
              mitigations: set[str] | None = None) -> bool:
        legs = {"data_labels", "egress_allowlist", "approval_node"}
        mitigations = mitigations or set()
        if private_data and untrusted_content and external_egress and not legs <= mitigations:
            raise PermissionError("Rule of Two requires data labels, egress allowlist, and approval node")
        return True

    def validate_spec(self, spec, registry=None, **kwargs) -> bool:
        if kwargs:
            return self.check(**kwargs)
        validation = spec.validate(registry)
        if getattr(validation, "issues", ()):
            raise PermissionError("invalid workflow spec")
        nodes = list(getattr(spec, "nodes", ()))
        text = " ".join(str(getattr(n, "id", "")) + " " + str(getattr(n, "config", {})) for n in nodes).lower()
        private = any(word in text for word in ("private", "personal", "secret", "pii"))
        untrusted = any(word in text for word in ("untrusted", "external", "web_search", "web"))
        egress = any(word in text for word in ("egress", "http", "url", "send", "publish"))
        mitigations = set()
        if "label" in text or "classification" in text:
            mitigations.add("data_labels")
        if "allowlist" in text:
            mitigations.add("egress_allowlist")
        if "approval" in text or "requires_approval" in text:
            mitigations.add("approval_node")
        return self.check(private_data=private, untrusted_content=untrusted,
                          external_egress=egress, mitigations=mitigations)

    def check_markdown(self, text: str, allowlist: Iterable[str]) -> bool:
        lowered = text.lower()
        allow = {str(x).lower().rstrip("/") for x in allowlist}
        urls = re.findall(r'https?://[^\s)\]>\"]+', text)
        for url in urls:
            parsed = urlsplit(url)
            if not parsed.hostname or parsed.hostname.lower().rstrip("/") not in allow:
                raise PermissionError("Rule of Two egress is not allowlisted")
        private = any(word in lowered for word in ("private", "personal data", "secret", "pii"))
        untrusted = any(word in lowered for word in ("untrusted", "external content", "web search"))
        external = any(word in lowered for word in ("http://", "https://", "egress", "send to", "publish"))
        if external and (not allow or not urls):
            raise PermissionError("Rule of Two egress is not allowlisted")
        mitigations = set()
        if "label" in lowered or "classification" in lowered:
            mitigations.add("data_labels")
        if any(item in lowered for item in allow):
            mitigations.add("egress_allowlist")
        if "approval" in lowered or "requires_approval" in lowered:
            mitigations.add("approval_node")
        return self.check(private_data=private, untrusted_content=untrusted,
                          external_egress=external, mitigations=mitigations)

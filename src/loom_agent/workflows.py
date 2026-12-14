"""M2 daily digest workflow: deterministic gate, model wording, bounded delivery."""
from __future__ import annotations

import json
from datetime import date
from typing import Any

from loom.core.model import ModelRequest

from .journal import Journal
from .sources import Material, collect


def _gate(items: list[Material], *, journal: Journal, quiet: bool, generated: bool) -> list[Material]:
    if quiet:
        journal.append("digest_suppressed", {"reason": "quiet_hours", "count": len(items)})
        return []
    if generated:
        journal.append("digest_suppressed", {"reason": "already_generated", "count": len(items)})
        return []
    if not items:
        journal.append("digest_suppressed", {"reason": "no_material", "count": 0})
    return items


def daily_digest(config: Any, *, journal: Journal, model: Any | None = None, quiet: bool = False) -> dict[str, Any]:
    items, skipped = collect(config)
    today = date.today().isoformat()
    generated = any(r.get("kind") == "digest" and r.get("payload", {}).get("date") == today for r in journal.records())
    candidates = _gate(items, journal=journal, quiet=quiet, generated=generated)
    if not candidates:
        result = {"date": today, "items": [], "skipped": skipped, "status": "skipped"}
        journal.append("digest", result)
        return result
    if model is None:
        from loom.models import ScriptedModel
        model = ScriptedModel([json.dumps([{"text": x.summary, "citation": x.citation()} for x in candidates])])
    prompt = "Rewrite and order these materials as JSON list; preserve citation for every item:\n" + "\n".join(f"- {x.citation()}: {x.summary}" for x in candidates)
    request = ModelRequest(messages=[{"role": "user", "content": prompt}], tools=[])
    import asyncio
    async def run() -> tuple[str, dict[str, Any]]:
        text, usage = "", {}
        async for event in model.complete(request):
            if event.kind == "text": text += event.text or ""
            usage.update({k: getattr(event, k) for k in ("input_tokens", "output_tokens", "cost") if getattr(event, k, None) is not None})
        return text, usage
    text, usage = asyncio.run(run())
    try: proposed = json.loads(text)
    except (json.JSONDecodeError, TypeError): proposed = []
    by_citation = {item.citation(): item for item in candidates}
    output = []
    for entry in proposed if isinstance(proposed, list) else []:
        if not isinstance(entry, dict) or entry.get("citation") not in by_citation: continue
        source = by_citation[entry["citation"]]
        output.append({"text": str(entry.get("text", source.summary)), "citation": source.citation(), "source": source.source, "timestamp": source.timestamp, "external": source.external})
        if len(output) >= config.digest_max_items: break
    result = {"date": today, "items": output, "skipped": skipped, "status": "success", "usage": usage}
    journal.append("digest", result)
    config.digest_dir.mkdir(parents=True, exist_ok=True)
    (config.digest_dir / f"{today}.json").write_text(json.dumps(result, ensure_ascii=False, indent=2), encoding="utf-8")
    return result


def daily_digest_spec() -> dict[str, Any]:
    """Return the public-API-shaped declarative workflow description."""
    return {"name": "daily_digest", "stages": ["collect", "script_gate", "model", "limit", "deliver"]}

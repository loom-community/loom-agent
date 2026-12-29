"""Fail-closed command line interface."""

from __future__ import annotations

import argparse
import json
import os
from dataclasses import asdict
from datetime import date
from pathlib import Path

from .app import PersonalApp
from .config import Config


def parser() -> argparse.ArgumentParser:
    root = argparse.ArgumentParser(prog="loom-agent")
    commands = root.add_subparsers(dest="command")
    commands.add_parser("init")
    memory = commands.add_parser("memory")
    actions = memory.add_subparsers(dest="action")
    listing = actions.add_parser("list")
    listing.add_argument("--all", action="store_true")
    show = actions.add_parser("show")
    show.add_argument("id")
    correct = actions.add_parser("correct")
    correct.add_argument("id")
    correct.add_argument("object")
    forget = actions.add_parser("forget")
    forget.add_argument("id")
    forget.add_argument("--yes", action="store_true")
    confirm = actions.add_parser("confirm")
    confirm.add_argument("id")
    journal = commands.add_parser("journal")
    journal.add_argument("action", choices=["verify", "show"])
    journal.add_argument("seq", type=int, nargs="?")
    commands.add_parser("budget")
    commands.add_parser("digest")
    commands.add_parser("run")
    plan = commands.add_parser("plan")
    plan_actions = plan.add_subparsers(dest="plan_action")
    propose = plan_actions.add_parser("propose")
    propose.add_argument("goal")
    propose.add_argument("--cost", type=float, default=0.0)
    for action in ("execute", "show"):
        command = plan_actions.add_parser(action)
        command.add_argument("approval_id")
    approvals = commands.add_parser("approvals")
    approval_actions = approvals.add_subparsers(dest="approval_action")
    for action in ("list", "show"):
        command = approval_actions.add_parser(action)
        if action == "show":
            command.add_argument("approval_id")
    approve = approval_actions.add_parser("approve")
    approve.add_argument("approval_id")
    approve.add_argument("plan_hash")
    reject = approval_actions.add_parser("reject")
    reject.add_argument("approval_id")
    commands.add_parser("studio")
    commands.add_parser("stop")
    commands.add_parser("resume")
    commands.add_parser("status")
    commands.add_parser("update")
    return root


def main(argv: list[str] | None = None) -> int:
    try:
        return _dispatch(argv)
    except (KeyError, PermissionError, ValueError, RuntimeError) as exc:
        # One boundary for every command: a kernel refusal is a reported error,
        # never a traceback, whichever entry point raised it.
        print(f"error: {exc}")
        return 1


def _dispatch(argv: list[str] | None = None) -> int:
    command_parser = parser()
    args = command_parser.parse_args(argv)
    if args.command is None:
        command_parser.print_help()
        return 0
    root = Path(os.environ.get("LOOM_AGENT_DATA_DIR", "~/.loom/agent")).expanduser()
    config_path = root / "config.toml"
    if args.command == "init":
        if config_path.exists():
            command_parser.error(f"already initialized: {root}")
        config = Config(data_dir=root)
        config.write(config_path)
        (root / "profile.md").write_text("# Profile\n", encoding="utf-8")
        print(f"Initialized {root}")
        print("Proactive defaults (all off): local_files=false, ics=false, web_search=false")
        print("Digest is configured for 08:30 (up to 3 items); run starts foreground scheduling")
        return 0
    if not config_path.exists():
        command_parser.error("not initialized; run init first")
    app = PersonalApp(Config.load(config_path))
    if args.command == "digest":
        from .workflows import daily_digest
        result = daily_digest(app.config, journal=app.journal)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    elif args.command == "run":
        from .scheduler import run_scheduler
        run_scheduler(app.config, app.journal)
    elif args.command == "plan":
        if args.plan_action == "propose":
            approval = app.propose(args.goal, args.cost)
            print(json.dumps(asdict(approval), ensure_ascii=False))
        elif args.plan_action == "execute":
            print(json.dumps(app.execute(args.approval_id), ensure_ascii=False))
        elif args.plan_action == "show":
            approval = app.approvals.show(args.approval_id)
            if approval is None:
                print(json.dumps(None))
            else:
                payload = asdict(approval)
                payload["outputs"] = app.outputs(args.approval_id)
                print(json.dumps(payload, ensure_ascii=False))
        else:
            command_parser.error("missing plan subcommand")
    elif args.command == "approvals":
        if args.approval_action == "list":
            print(json.dumps([asdict(item) for item in app.approvals.list()], ensure_ascii=False))
        elif args.approval_action == "show":
            item = app.approvals.show(args.approval_id)
            print(json.dumps(asdict(item) if item else None, ensure_ascii=False))
        elif args.approval_action == "approve":
            app.approvals.approve(args.approval_id, args.plan_hash)
            print(json.dumps(asdict(app.approvals.show(args.approval_id)), ensure_ascii=False))
        elif args.approval_action == "reject":
            app.approvals.reject(args.approval_id)
            print(json.dumps(asdict(app.approvals.show(args.approval_id)), ensure_ascii=False))
        else:
            command_parser.error("missing approvals subcommand")
    elif args.command == "studio":
        from .studio import render_inbox
        print(render_inbox(app.approvals))
    elif args.command == "stop":
        app.switch.stop()
        print(json.dumps({"stopped": True}, ensure_ascii=False))
    elif args.command == "resume":
        app.switch.resume()
        print(json.dumps({"stopped": False}, ensure_ascii=False))
    elif args.command == "status":
        print(json.dumps({"stopped": app.switch.stopped}, ensure_ascii=False))
    elif args.command == "update":
        # Preparation-only semantics: never download or replace code implicitly.
        event = app.journal.append("update_requested", {
            "mode": "user_triggered",
            "action": "notification_only",
            "message": "Check the release notes and update explicitly when available.",
        })
        print(json.dumps({"status": "notification_only", "seq": event["seq"]},
                         ensure_ascii=False))
    elif args.command == "memory" and args.action == "list":
        for claim in app.memory.list(args.all):
            print(json.dumps(asdict(claim), ensure_ascii=False))
    elif args.command == "memory" and args.action == "show":
        claim = app.memory.show(args.id)
        if claim is None:
            command_parser.error("claim not found")
        print(json.dumps(asdict(claim), ensure_ascii=False))
    elif args.command == "memory" and args.action == "correct":
        if app.memory.show(args.id) is None:
            raise KeyError(args.id)
        approval = app.propose_memory("correct", args.id, args.object)
        print(json.dumps(asdict(approval), ensure_ascii=False))
    elif args.command == "memory" and args.action == "confirm":
        claim = app.memory.show(args.id)
        if claim is None:
            raise KeyError(args.id)
        if claim.source == "external":
            raise ValueError("external claims cannot be confirmed")
        approval = app.propose_memory("confirm", args.id)
        print(json.dumps(asdict(approval), ensure_ascii=False))
        print("Approval proposed; approve it before executing the memory change.")
    elif args.command == "memory" and args.action == "forget":
        closure = app.memory.preview_forget(args.id)
        print(json.dumps(closure, ensure_ascii=False))
        if not args.yes:
            print("Preview only; pass --yes to forget")
        else:
            approval = app.propose_memory("forget", args.id)
            print(json.dumps(asdict(approval), ensure_ascii=False))
            print("Approval proposed; approve it before executing the memory change.")
    elif args.command == "journal":
        if args.action == "verify":
            if not app.journal.verify():
                print("INVALID")
                return 1
            print("OK")
        elif args.seq is not None:
            print(json.dumps(app.journal.read(args.seq), ensure_ascii=False))
        else:
            for record in app.journal.records():
                print(json.dumps(record, ensure_ascii=False))
    elif args.command == "budget":
        current = app.budget.snapshot()
        pending = sum(item.status == "pending" for item in app.approvals.list())
        print(json.dumps({**current, "date": date.today().isoformat(),
                          "limits": app.budget.limits, "queued": pending},
                         ensure_ascii=False))
    else:
        command_parser.error("missing subcommand")
    return 0

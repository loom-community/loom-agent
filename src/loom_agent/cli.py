"""Fail-closed command line interface."""

from __future__ import annotations

import argparse
import json
import os
from dataclasses import asdict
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
    journal = commands.add_parser("journal")
    journal.add_argument("action", choices=["verify", "show"])
    journal.add_argument("seq", type=int, nargs="?")
    commands.add_parser("budget")
    commands.add_parser("digest")
    commands.add_parser("run")
    return root


def main(argv: list[str] | None = None) -> int:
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
    elif args.command == "memory" and args.action == "list":
        for claim in app.memory.list(args.all):
            print(json.dumps(asdict(claim), ensure_ascii=False))
    elif args.command == "memory" and args.action == "show":
        claim = app.memory.show(args.id)
        if claim is None:
            command_parser.error("claim not found")
        print(json.dumps(asdict(claim), ensure_ascii=False))
    elif args.command == "memory" and args.action == "correct":
        print(app.memory.correct(args.id, args.object))
    elif args.command == "memory" and args.action == "forget":
        closure = app.memory.preview_forget(args.id)
        print(json.dumps(closure, ensure_ascii=False))
        if not args.yes:
            print("Preview only; pass --yes to forget")
        else:
            app.memory.forget(args.id)
            print("Forgotten")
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
        print(
            f"Configured limits (M3 enforcement): ¥{app.config.daily_budget_yuan:g}/day, "
            f"reach {app.config.daily_reach_limit}/day, approvals {app.config.daily_approval_limit}/day"
        )
    else:
        command_parser.error("missing subcommand")
    return 0

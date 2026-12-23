"""Build a platform loom-agent binary with PyInstaller (preparation only).

PyInstaller cannot cross-compile: run this on the target platform (the CI
matrix builds darwin-arm64 and linux-x64 on native runners). The script never
installs packages implicitly and never publishes anything.

Usage:
    python scripts/build-binary.py [--platform darwin-arm64] [--no-smoke]

Requires PyInstaller plus the runtime deps (loom-runtime or a sibling ../loom
checkout, pydantic, ddgs) importable by the running interpreter, e.g.:
    uv venv /tmp/loom-build && uv pip install --python /tmp/loom-build/bin/python \
        pyinstaller "loom-runtime>=0.0.10,<0.1"
"""

from __future__ import annotations

import argparse
import hashlib
import importlib.util
import os
import platform
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent


def host_platform() -> str | None:
    machine = platform.machine().lower()
    arch = {"arm64": "arm64", "aarch64": "arm64", "x86_64": "x64", "amd64": "x64"}.get(machine)
    system = {"darwin": "darwin", "linux": "linux"}.get(sys.platform)
    return f"{system}-{arch}" if system and arch else None


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def smoke(binary: Path) -> None:
    help_run = subprocess.run(
        [str(binary), "--help"], check=False, capture_output=True, text=True, timeout=120
    )
    if help_run.returncode != 0 or "loom-agent" not in help_run.stdout:
        raise RuntimeError(f"--help smoke failed (exit {help_run.returncode}): {help_run.stderr[:500]}")
    print(f"smoke: --help exit 0 ({len(help_run.stdout)} bytes)")
    with tempfile.TemporaryDirectory(prefix="loom-agent-smoke-") as data_dir:
        env = {**os.environ, "LOOM_AGENT_DATA_DIR": data_dir}
        init = subprocess.run(
            [str(binary), "init"], check=False, capture_output=True, text=True, env=env, timeout=120
        )
        if init.returncode != 0 or "Initialized" not in init.stdout:
            raise RuntimeError(f"init smoke failed (exit {init.returncode}): {init.stderr[:500]}")
        print(f"smoke: init exit 0 -> {init.stdout.splitlines()[0]}")
        verify = subprocess.run(
            [str(binary), "journal", "verify"], check=False, capture_output=True, env=env,
            text=True, timeout=120
        )
        if verify.returncode != 0 or verify.stdout.strip() != "OK":
            raise RuntimeError(f"journal verify smoke failed: {verify.stderr[:500]}")
        print("smoke: journal verify exit 0 (OK)")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--platform", default=None, help="target platform label (must equal the host)")
    parser.add_argument("--distpath", type=Path, default=ROOT / "dist")
    parser.add_argument("--workpath", type=Path, default=ROOT / "build" / "pyinstaller")
    parser.add_argument("--no-smoke", action="store_true", help="skip the --help/init/verify smoke run")
    args = parser.parse_args(argv)

    host = host_platform()
    target = args.platform or host
    if host is None or target != host:
        print(f"error: PyInstaller cannot cross-compile (host={host}, requested={target}); "
              "build on the target platform runner.", file=sys.stderr)
        return 2
    if importlib.util.find_spec("PyInstaller") is None:
        print("error: PyInstaller is not importable by this interpreter; "
              "install it explicitly first (e.g. uv pip install pyinstaller).", file=sys.stderr)
        return 2
    if not (ROOT / "src" / "loom_agent" / "cli.py").is_file():
        print(f"error: {ROOT} is not the loom-agent checkout root", file=sys.stderr)
        return 2

    args.workpath.mkdir(parents=True, exist_ok=True)
    entry = args.workpath / "entry_loom_agent.py"
    entry.write_text("from loom_agent.cli import main\n\nif __name__ == '__main__':\n    raise SystemExit(main())\n",
                     encoding="utf-8")
    name = f"loom-agent-{target}"
    command = [
        sys.executable, "-m", "PyInstaller", "--noconfirm", "--clean", "--onefile",
        "--name", name,
        "--distpath", str(args.distpath), "--workpath", str(args.workpath),
        "--specpath", str(args.workpath),
        "--paths", str(ROOT / "src"),
        "--collect-submodules", "loom_agent",
        "--collect-submodules", "loom",
        "--collect-all", "ddgs",
        "--hidden-import", "zoneinfo",
    ]
    sibling_loom = ROOT.parent / "loom" / "src"
    if (sibling_loom / "loom").is_dir():
        command += ["--paths", str(sibling_loom)]
    command.append(str(entry))
    print("running:", " ".join(command))
    subprocess.run(command, check=True)

    binary = args.distpath / name
    if not binary.is_file():
        print(f"error: expected artifact missing: {binary}", file=sys.stderr)
        return 1
    binary.chmod(0o755)
    print(f"built {binary} ({binary.stat().st_size} bytes)")
    print(f"sha256 {sha256_file(binary)}")
    if not args.no_smoke:
        smoke(binary)
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

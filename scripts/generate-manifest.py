"""Generate or verify a SHA256 manifest for loom-agent release binaries.

Stdlib only; reads the given files and writes only the output manifest.
Generate:  python scripts/generate-manifest.py dist/loom-agent-* -o dist/manifest.json
Verify:    python scripts/generate-manifest.py --verify dist/manifest.json
Verify resolves artifact names relative to the manifest's directory and
recomputes sha256/size; any mismatch or missing file exits 1 (fail-closed).
"""

from __future__ import annotations

import argparse
import hashlib
import json
import re
import sys
from datetime import UTC, datetime
from pathlib import Path

_PLATFORM_RE = re.compile(r"^loom-agent-(darwin|linux)-(arm64|x64)$")


def sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            digest.update(chunk)
    return digest.hexdigest()


def artifact(path: Path) -> dict:
    match = _PLATFORM_RE.match(path.name)
    return {
        "name": path.name,
        "platform": f"{match.group(1)}-{match.group(2)}" if match else None,
        "size_bytes": path.stat().st_size,
        "sha256": sha256_file(path),
    }


def generate(paths: list[Path], output: Path) -> int:
    files = []
    for path in paths:
        if not path.is_file():
            print(f"error: not a file: {path}", file=sys.stderr)
            return 2
        files.append(path)
    if not files:
        print("error: no input files", file=sys.stderr)
        return 2
    manifest = {
        "schema": 1,
        "generated_at_utc": datetime.now(UTC).isoformat(),
        "artifacts": sorted((artifact(path) for path in files), key=lambda a: a["name"]),
    }
    output.parent.mkdir(parents=True, exist_ok=True)
    temp = output.with_suffix(output.suffix + ".tmp")
    temp.write_text(json.dumps(manifest, indent=2) + "\n", encoding="utf-8")
    temp.replace(output)
    print(f"wrote {output} ({len(manifest['artifacts'])} artifacts)")
    return 0


def verify(manifest_path: Path) -> int:
    try:
        manifest = json.loads(manifest_path.read_text(encoding="utf-8"))
        artifacts = manifest["artifacts"]
    except (OSError, ValueError, KeyError) as exc:
        print(f"error: invalid manifest: {exc}", file=sys.stderr)
        return 2
    failures = 0
    for entry in artifacts:
        path = manifest_path.parent / entry["name"]
        if not path.is_file():
            print(f"MISSING {entry['name']}")
            failures += 1
            continue
        actual = sha256_file(path)
        if actual != entry.get("sha256") or path.stat().st_size != entry.get("size_bytes"):
            print(f"MISMATCH {entry['name']}")
            failures += 1
        else:
            print(f"OK {entry['name']} {actual[:12]}…")
    if failures:
        print(f"verify failed: {failures} artifact(s)", file=sys.stderr)
        return 1
    print(f"verify ok: {len(artifacts)} artifact(s)")
    return 0


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("paths", nargs="+", type=Path)
    parser.add_argument("-o", "--output", type=Path, default=Path("manifest.json"))
    parser.add_argument("--verify", action="store_true", help="verify the given manifest instead of generating")
    args = parser.parse_args(argv)
    if args.verify:
        if len(args.paths) != 1:
            parser.error("--verify takes exactly one manifest path")
        return verify(args.paths[0])
    return generate(args.paths, args.output)


if __name__ == "__main__":
    raise SystemExit(main())

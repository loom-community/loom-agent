#!/usr/bin/env node
// bin target for @loom-community/loom-agent.
// Resolves the platform binary installed through optionalDependencies and
// forwards argv/stdio/exit status. Fails closed when no binary is available:
// the npm distribution is preparation-only and nothing is downloaded or
// executed from the network here (no silent self-update).
"use strict";

const fs = require("node:fs");
const path = require("node:path");
const crypto = require("node:crypto");
const { spawn } = require("node:child_process");
const { createRequire } = require("node:module");

const ROOT = path.join(__dirname, "..");
const PLATFORM_PACKAGES = {
  "darwin-arm64": "@loom-community/loom-agent-darwin-arm64",
  "linux-x64": "@loom-community/loom-agent-linux-x64",
};

function platformKey() {
  return `${process.platform}-${process.arch}`;
}

function sha256(file) {
  return crypto.createHash("sha256").update(fs.readFileSync(file)).digest("hex");
}

function readRecord() {
  const recordPath = path.join(ROOT, ".binary.json");
  try {
    const record = JSON.parse(fs.readFileSync(recordPath, "utf8"));
    if (record.platform === platformKey() && record.binary && record.sha256) {
      return record;
    }
  } catch {
    /* no valid record */
  }
  return null;
}

function platformPackageDir() {
  const name = PLATFORM_PACKAGES[platformKey()];
  if (!name) return null;
  for (const base of [path.join(ROOT, "package.json"), path.join(process.cwd(), "package.json")]) {
    try {
      const req = createRequire(base);
      return path.dirname(req.resolve(`${name}/package.json`));
    } catch {
      /* optional package not installed; try next base */
    }
  }
  return null;
}

function expectedSha256(record, pkgDir) {
  if (record) return record.sha256;
  try {
    const manifest = JSON.parse(fs.readFileSync(path.join(pkgDir, "manifest.json"), "utf8"));
    const artifact = (manifest.artifacts || []).find(
      (a) => a.name === "loom-agent" || a.platform === platformKey()
    );
    return artifact ? artifact.sha256 : null;
  } catch {
    return null;
  }
}

function main() {
  const record = readRecord();
  const pkgDir = platformPackageDir();
  const binary =
    record && fs.existsSync(record.binary)
      ? record.binary
      : pkgDir
        ? path.join(pkgDir, "bin", "loom-agent")
        : null;
  if (!binary || !fs.existsSync(binary)) {
    process.stderr.write(
      `loom-agent: no platform binary available for ${platformKey()}.\n` +
        "The npm distribution is preparation-only: platform packages are not published yet.\n" +
        "Install from a source checkout instead (uv sync, then .venv/bin/loom-agent); see README.\n"
    );
    process.exit(1);
  }
  const expected = expectedSha256(record, pkgDir);
  if (!expected) {
    process.stderr.write("loom-agent: no SHA256 pin available for the platform binary; refusing to run it.\n");
    process.exit(1);
  }
  const actual = sha256(binary);
  if (actual !== expected) {
    process.stderr.write(
      `loom-agent: SHA256 mismatch for ${binary}; refusing to run a tampered binary.\n` +
        `  expected ${expected}\n  actual   ${actual}\n`
    );
    process.exit(1);
  }
  const child = spawn(binary, process.argv.slice(2), { stdio: "inherit" });
  child.on("error", (err) => {
    process.stderr.write(`loom-agent: failed to start ${binary}: ${err.message}\n`);
    process.exit(1);
  });
  child.on("exit", (code, signal) => {
    if (signal) {
      process.kill(process.pid, signal);
    } else {
      process.exit(code === null ? 1 : code);
    }
  });
}

main();

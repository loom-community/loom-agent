#!/usr/bin/env node
// postinstall for @loom-community/loom-agent (preparation-only distribution).
// Links the platform binary shipped by the optional platform package:
//   1. resolve @loom-community/loom-agent-<platform> from node_modules
//   2. verify its SHA256 against the manifest.json shipped inside it
//   3. record the verified binary path in .binary.json for scripts/launch.js
// No network access, no downloads, no silent self-update. When the optional
// platform package is absent (placeholders are unpublished), install succeeds
// with an explicit notice and the launcher fails closed at runtime.
"use strict";

const fs = require("node:fs");
const path = require("node:path");
const crypto = require("node:crypto");
const { createRequire } = require("node:module");

const ROOT = path.join(__dirname, "..");
const PLATFORM_PACKAGES = {
  "darwin-arm64": "@loom-community/loom-agent-darwin-arm64",
  "linux-x64": "@loom-community/loom-agent-linux-x64",
};

function sha256(file) {
  return crypto.createHash("sha256").update(fs.readFileSync(file)).digest("hex");
}

function resolvePlatformPackage(name) {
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

function main() {
  if (process.env.LOOM_AGENT_SKIP_POSTINSTALL === "1") {
    console.log("loom-agent postinstall: skipped (LOOM_AGENT_SKIP_POSTINSTALL=1)");
    return 0;
  }
  const key = `${process.platform}-${process.arch}`;
  const name = PLATFORM_PACKAGES[key];
  if (!name) {
    console.log(`loom-agent postinstall: unsupported platform ${key}; no binary linked.`);
    return 0;
  }
  const pkgDir = resolvePlatformPackage(name);
  if (!pkgDir) {
    console.log(
      `loom-agent postinstall: ${name} is not installed (platform packages are unpublished placeholders).\n` +
        "Nothing was downloaded or linked. The loom-agent bin will fail closed until a platform\n" +
        "package is available; use a source checkout (uv sync) in the meantime."
    );
    return 0;
  }
  const binary = path.join(pkgDir, "bin", "loom-agent");
  const manifestPath = path.join(pkgDir, "manifest.json");
  if (!fs.existsSync(binary) || !fs.statSync(binary).isFile()) {
    console.error(`loom-agent postinstall: ${name} ships no bin/loom-agent; refusing to link.`);
    return 1;
  }
  if (!fs.existsSync(manifestPath)) {
    console.error(`loom-agent postinstall: ${name} ships no manifest.json; refusing to link an unverified binary.`);
    return 1;
  }
  const manifest = JSON.parse(fs.readFileSync(manifestPath, "utf8"));
  const artifact = (manifest.artifacts || []).find(
    (a) => a.name === "loom-agent" || a.name === path.basename(binary) || a.platform === key
  );
  if (!artifact || !artifact.sha256) {
    console.error(`loom-agent postinstall: manifest.json has no sha256 for ${key}; refusing to link.`);
    return 1;
  }
  const actual = sha256(binary);
  if (actual !== artifact.sha256) {
    console.error(
      `loom-agent postinstall: SHA256 mismatch for ${binary}\n  expected ${artifact.sha256}\n  actual   ${actual}`
    );
    return 1;
  }
  fs.chmodSync(binary, 0o755);
  fs.writeFileSync(
    path.join(ROOT, ".binary.json"),
    JSON.stringify({ platform: key, package: name, binary, sha256: actual }, null, 2) + "\n"
  );
  console.log(`loom-agent postinstall: linked verified ${key} binary (${actual.slice(0, 12)}…)`);
  return 0;
}

process.exit(main());

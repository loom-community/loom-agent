# Third-party notices

This file records code and other copyrightable material incorporated into this project.
It is part of the release source and must be updated before each distribution.

## Current dependencies

- `loom-runtime` — PyPI package, version `0.0.5` in `uv.lock`; retain its upstream license
  and notices when redistributing binaries.
- Runtime dependencies resolved by `loom-runtime` and this project (`pydantic`, `ddgs`, and
  transitive packages) remain governed by their own licenses. A generated distribution must
  ship the corresponding notices or a machine-readable source manifest.

## nanoMuse base source

nanoMuse is GPL-3.0-or-later. `clients/loom-agent/` is a selective base import of the
`nano-muse/nanoMuse` repository, cloned at commit
`85b5b789224bc308ec37446fdecffdcc2afab07e` from
https://github.com/nano-muse/nanoMuse. The imported source retains its original copyright
and license notices. This repository's visible Web and package branding has been changed to
loom-agent; internal module names remain nanoMuse where changing them would break the upstream
pullable subtree or protocol paths.

| File in this repository | Original nanoMuse path/revision | Copyright notice | License | Change summary |
| --- | --- | --- | --- | --- |
| `clients/loom-agent/` | `nano-muse/nanoMuse@85b5b789224bc308ec37446fdecffdcc2afab07e` | retained in imported files | GPL-3.0-or-later | selective base, visible Web/package labels changed |

Copied material must retain its copyright and license notices, identify modifications, and
remain compatible with the GPL-3.0-only distribution of this project. The maintenance policy
freezes the imported client for selective use, while incremental work continues in the
Python kernel and Chinese connectors. Relay content persistence remains a known difference
scheduled for P4 handling. Do not copy merely because two projects share an architectural idea.

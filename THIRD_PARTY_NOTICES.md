# Third-party notices

This file records code and other copyrightable material incorporated into this project.
It is part of the release source and must be updated before each distribution.

## Current dependencies

- `loom-runtime` — PyPI package, version `0.0.5` in `uv.lock`; retain its upstream license
  and notices when redistributing binaries.
- Runtime dependencies resolved by `loom-runtime` and this project (`pydantic`, `ddgs`, and
  transitive packages) remain governed by their own licenses. A generated distribution must
  ship the corresponding notices or a machine-readable source manifest.

## nanoMuse — reserved entry

nanoMuse is GPL-3.0. No nanoMuse source code, prose, assets, or implementation is currently
copied into this repository. If a future change copies any nanoMuse material, add one entry
per copied file before merging:

| File in this repository | Original nanoMuse path/revision | Copyright notice | License | Change summary |
| --- | --- | --- | --- | --- |
| _to be filled when copying begins_ | _required_ | _required_ | GPL-3.0 | _required_ |

Copied material must retain its copyright and license notices, identify modifications, and
remain compatible with the GPL-3.0-only distribution of this project. Do not copy merely
because two projects share an architectural idea.

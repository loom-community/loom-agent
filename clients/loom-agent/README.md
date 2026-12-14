# loom-agent client base

This directory is the selective client base for loom-agent. It was imported from the
GPL-3.0-or-later project `nano-muse/nanoMuse` at commit
`85b5b789224bc308ec37446fdecffdcc2afab07e`.

The visible product name in the Web client, PWA manifest, package metadata, and icon is
`loom-agent`. Internal module names and upstream paths remain where changing them would break
the pullable client subtree or its protocols. Copyright and license notices from the source
project remain in this tree. See the repository-level `THIRD_PARTY_NOTICES.md` for the full
provenance record.

## Selective maintenance

The imported client is frozen for selective use. New governance behaviour is implemented in
the Python kernel under `../src/loom_agent/`; connector work is maintained separately,
including Chinese connectors. Relay persistence of content is a known difference reserved for
P4. This repository does not claim that this imported client is a Flutter implementation.

## Platforms in this base

- `web/`: Vite and React Web client.
- `harness/desktop/`: desktop shell and governance-kernel plugin.
- `android/src/android/`: Android client subtree.
- `android/src/ios/`: iOS client subtree.
- `nanomuse/`: upstream Python runtime kept as imported client support code, separate from
  the loom-agent governance kernel.

Run the platform commands from the imported source documentation when changing this frozen
base. The P1 build evidence and known Android blocker are recorded in
`../../docs/p1-build-report.md`.

## License

GPL-3.0-or-later for the imported source. The surrounding loom-agent governance kernel is
GPL-3.0-only. Preserve notices and update `../../THIRD_PARTY_NOTICES.md` for any future
copied or modified third-party material.

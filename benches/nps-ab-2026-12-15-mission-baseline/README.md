# Fresh frozen baseline — PR #33 mission audit

Frozen at 2026-12-15T05:31:03+00:00, before any source edits in this audit.

## Identity and configuration

- Source commit: `a8463006e320986057f6e618bc27afd136ef5282`; source tree: `66630ca7d84be634a6697e5d356a6e05794f6bb5`.
- Isolated detached worktree was clean before building; see `environment.txt`.
- Build: `cargo build --release --locked --offline`; Rust 1.100.1; default features; release profile with fat LTO and one codegen unit; portable CPU target.
- Binary SHA-256: `ac09103ec9bcb9d21ff1e9ab14de71ffbf6adecfda8c30524a903abf09b2432e`; retained outside Git at `/home/user/baseline/flawless-a846300-mission`.
- Runs: five complete `taskset -c 0 <binary> bench` executions; 12 fixed positions, depth 10, one thread, 16 MiB hash / 2,097,152 entries.
- Host: Linux x86_64, two visible CPUs, CPU 0 pinned. Timing is sandbox-specific and load-sensitive.
- Build and raw run output, environment, machine-readable metrics, and summary are retained here.

## Frozen values

Every run passed the binary/source/compiler/config fingerprints and returned signature `3bf8b925538adbe2` with 49,989,600 nodes. Frozen best-observed values follow the declared optimization direction:

- Elapsed time (lower is better): best `48.39` s; median `49.12` s; range `48.39-51.54` s.
- NPS (higher is better): best `1033094`; median `1017662`; range `969829-1033094`.

This is a baseline record, not a performance or strength claim. Do not combine these standalone values with interleaved A/B pairs; pair analyses must use only their own matched runs.

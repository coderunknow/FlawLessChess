# Fresh pre-change benchmark baseline — PR #33 developer/release audit

Frozen before any new CI/CD feature or fix in the 2026-12-16 audit round.

## Identity and build

- PR-head source commit: `6f86a1393267ad0573f256a134c49d77766ee039`
- Source tree: `4d6ea751c996be6463333fe5f58827e0e4211db3`
- Clean detached worktree: `/tmp/flawless-pr33-audit-baseline-6f86`
- Rust: 1.100.1 (`20ddd01716a87c0fcf06ae4752d85a4abc15bcdf`)
- Build: `cargo build --release --locked --offline`; no optional features; `lto=fat`, `codegen-units=1`
- Binary SHA-256: `c8fc1d2db5b42d50c0135f66db6fe6f4a67958e2e946c3f856d6d3d467b9f65b`
- Cargo.lock SHA-256: `2ed964d13ea02b0aed4aa3646027e3ed3c596790514d69833cf7c3207acccf0f`

## Fixed benchmark configuration

- Command: `taskset --cpu-list 0 <binary> bench`
- Release CLI benchmark, 12 built-in positions, depth 10, one thread, Hash 16 MiB (2,097,152 TT entries)
- Host: x86_64 Linux, Intel Xeon @ 2.60 GHz; 2 logical CPUs on one physical core; runs pinned to logical CPU 0
- Each raw output records the embedded source SHA and the fixed benchmark signature/node count.
- Ten clean sequential runs; all ten verified source `6f86a139…`, signature `3bf8b925538adbe2`, and exactly 49,989,600 nodes.

## Baseline values

Use the best verified baseline as required by the task's comparison rule:

- Lower-is-better elapsed time: **37.830 s** (minimum of 10; median 39.140 s)
- Higher-is-better throughput: **1,321,502 NPS** (maximum of 10; median 1,277,324 NPS)
- Observed NPS range: 1,226,840–1,321,502; observed elapsed range: 37.830–40.750 s
- These are sandbox throughput measurements only, not playing-strength or rating evidence.

Raw logs: `run-01.txt` … `run-10.txt`; runner table: `runs.tsv`; environment and tool versions: `environment.txt`, `rustc-vv.txt`, `cargo-version.txt`; build log: `build.log`; executable hash: `binary.sha256`.

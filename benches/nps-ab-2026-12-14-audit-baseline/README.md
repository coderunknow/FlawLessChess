# Frozen baseline — pre-change HEAD `a8463006e320986057f6e618bc27afd136ef5282`

Recorded before any source edits for this audit. The Dec 12 artifact `benches/checkfacts_bench_2026-12-12.txt` was **not** accepted as the baseline: it fingerprints a different source SHA with `-dirty`, so it cannot identify a reproducible clean commit. This exact-head baseline was built locally and verified before changes.

## Pinned configuration

- Source commit: `a8463006e320986057f6e618bc27afd136ef5282`; clean worktree before baseline.
- Build: `cargo build --release --locked`; Rust `1.100.1 (20ddd01716a87c0fcf06ae4752d85a4abc15bcdf)`; release profile `lto=fat`, `codegen-units=1`, default portable CPU target, no optional features.
- Binary SHA-256: `ac09103ec9bcb9d21ff1e9ab14de71ffbf6adecfda8c30524a903abf09b2432e`.
- Command: `taskset -c 0 ./target/release/flawless bench`; one thread, 12 fixed FENs, depth 10, 16 MiB hash / 2,097,152 TT entries.
- Host: Linux x86_64, Intel Xeon Processor @ 2.60 GHz, 2 visible CPUs; runs pinned to CPU 0. Wall-time/NPS are sandbox measurements and remain load-sensitive.
- Run policy: five consecutive complete runs; every run gated on the exact source SHA, bench signature and node count. Full raw outputs are `run-01.txt` through `run-05.txt`; machine-readable metrics are in `runs.tsv`.

## Frozen results

- Value identity: signature `3bf8b925538adbe2`; **49,989,600 nodes** on every run.
- Best observed baseline (the frozen best for lower-is-better elapsed / higher-is-better NPS): **36.71 s / 1,361,627 NPS**.
- Median: **37.89 s / 1,319,277 NPS**.
- Observed range: **36.71–39.55 s**, **1,263,999–1,361,627 NPS**.

The saved diagnostic `profile-search.txt` was built from the same pre-change source with `--features profile-search`; it reported the same 49,989,600-node workload but took 81.54 s because per-call timers materially perturb execution. It is attribution evidence only, not a speed measurement. It exposed a broken instrumentation counter (`ORDER_CALLS=0` while `ORDER_NS` was nonzero); the audit fixes and tests that counter.

No performance claim may use a run from another source SHA or mix these values with a differently configured run. Follow-up A/B runs must use this saved binary and identical pinning/configuration; values and legal behavior must be checked independently of timing.

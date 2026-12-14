# Frozen pre-change baseline — UCI/product hardening follow-up

Recorded before source changes for this run. This replaces the preceding A/B artifact as the
immediately preceding *valid* benchmark reference for this follow-up: the prior candidate binary
reported a `-dirty` source fingerprint and was not built from this branch's exact head.

## Identity and configuration

- Source commit: `efb5dfb4b0bc4ceba0103767fe71f090eca9f6d6`.
- Source tree: `15f090bdf49cc5527dcddef07a337545b6bb0362`.
- Worktree was clean before measurement; the benchmark source fingerprint is the exact commit,
  not a dirty tree.
- Binary SHA-256: `6ad8809640e65bcebfbf281275d187d9a0ffe75aacd0f3667f1ee31ac92e1b36`.
- Rust: `1.100.1 (20ddd01716a87c0fcf06ae4752d85a4abc15bcdf)`.
- Build: release profile (`lto=fat`, `codegen-units=1`), default features, portable target, no
  profiling instrumentation; `cargo build --release --locked`.
- Command: `taskset -c 0 ./target/release/flawless bench` — 12 fixed FENs, depth 10, one search
  thread, 16 MiB transposition table (2,097,152 entries).
- Host: Linux x86_64, Intel Xeon Processor @ 2.60 GHz, 2 visible CPUs; one core pinned. Wall time
  is sandbox/load sensitive.
- Five consecutive raw runs are saved here. Every run was checked for source SHA, binary SHA,
  signature `3bf8b925538adbe2`, and exactly 49,989,600 nodes.

## Baseline values

| Metric | Mean | Median | Best observed (optimization direction) | Range |
|---|---:|---:|---:|---:|
| Elapsed seconds (lower is better) | 51.71 | 51.43 | 51.21 s | 51.21–52.92 |
| NPS (higher is better) | 966,783 | 972,082 | 976,185 | 944,591–976,185 |

The performance result is the exact `efb5dfb` baseline for this run, not the older historical
`a846300` comparison. Follow-up pairs will interleave this saved executable with the candidate
under the same pinning/configuration. Equal signature/nodes establish value identity for the fixed
bench only; neither NPS nor this baseline is a strength/rating claim.

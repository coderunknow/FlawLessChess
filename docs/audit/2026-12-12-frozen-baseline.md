# Frozen pre-change baseline — 2026-12-12

This is the current branch's baseline, captured before implementation. Do not substitute earlier
session results for this A/B reference.

## Identity and configuration

- Branch: `arena/b8778bd1-flawlesschess`.
- Commit: `5e7ddfd7b08b1a7c3a27b0fdfc5fca85a0b42300`.
- Tree: `89624d1c19cce0c30faf72333fa09a5617e04e29`; working tree clean at capture.
- Release binary SHA-256: `29a305b91b3ec39acde480b7016d11129ca3f4e1dfbf13db6e60a6486d0c00c5`.
- Rust: `1.100.1 (20ddd01716a87c0fcf06ae4752d85a4abc15bcdf)`; release profile (`lto=fat`, one codegen unit).
- Host: Linux x86_64, 2-vCPU sandbox; timing runs pinned to CPU 0 with `taskset -c 0`.
- Benchmark: `flawless bench`, 12 fixed positions, depth 10, 1 search thread, 16 MiB TT
  (2,097,152 entries); alternating A/B will use this same binary, executable, affinity and config.

## Verified baseline gates

- `cargo fmt --all -- --check`: PASS.
- `cargo clippy --release --all-targets --all-features -- -D warnings`: PASS.
- `cargo test --release --locked --no-fail-fast`: PASS, 426 passed / 0 failed.
- `cargo build --release --locked`: PASS.
- `flawless selfcheck`: PASS (302 symmetry pairs, four perft gates, 302 legality differentials).
- All 42 Python suites listed by `.github/workflows/ci.yml`: PASS.
- `scripts/final_gate.sh`: **INCOMPLETE, not a pass**. The aggregate command reached its 1,800-second
  tool limit while running `selfplay_clock_probe.py ... 15000 150 200 40`; every earlier step recorded
  in `/tmp/flawless-baseline-5e7ddfd/final-gate/summary.txt` returned 0. That exact probe was rerun
  independently on the frozen binary and passed 200 plies in 54.96 s with zero failures. The final-gate
  invocation itself did not record that step's exit code, the subsequent full-game probes, or its
  clean-end check, so the overall gate remains incomplete.

## Reproducible benchmark baseline

Five consecutive pinned runs of the frozen binary all produced signature
`a5705924fdd4b5d1` and exactly `28,293,211` nodes. NPS results (higher is better):

| Run | NPS | Elapsed |
|---:|---:|---:|
| 1 | 906,586 | 31.21 s |
| 2 | **914,092** | 30.95 s |
| 3 | 906,015 | 31.23 s |
| 4 | 898,096 | 31.50 s |
| 5 | 909,899 | 31.09 s |
| Mean | 906,937.6 | 31.196 s |
| Median | 906,586 | — |

The best verified baseline NPS is **914,092** (run 2); all five rows are retained under
`/tmp/flawless-baseline-5e7ddfd/bench-{1..5}.log`. The signature and node total are identity/correctness
signals, not a throughput metric. No Elo or playing-strength claim is made.

## Pre-change UCI bug reproductions

- `go mate 1` on the repository's mate-in-one fixture emitted mate-in-one info through depth 6 but
  no `bestmove` in 750 ms: the parser explicitly ignored `mate`, classified the request as
  unbounded, and continued searching instead of finishing the requested finite task.
- `go perft 2` emitted `info string go token ignored: perft` and started ordinary iterative search
  (depth 10 was observed), instead of returning perft counts. The output keyword was already
  reserved as a `searchmoves` terminator, so silently falling through was especially confusing.
- Baseline-only diagnostic: start-position perft(7) completed at 3,195,901,860 nodes in 48.185 s;
  perft(8) exceeded a 180-second local timeout. This is not a pass/fail gate; it motivates a hard
  node budget for the new UCI perft diagnostic so pathological requests cannot monopolize a GUI.

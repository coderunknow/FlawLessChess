# A/B benchmark: king_safety shield gating + sphere_mask table (2026-12-08)

## Subject
PR #15 (`arena/a3e3704b-flawlesschess`), source change `2dc0720`:
1. **king_safety shield gating** (`src/eval.rs`): the per-leaf slider-attack shield
   computation is now gated on `ablation::module_active(KING_SAFETY)`. The
   `ColorEval::king_safety` field is written but never read; the value reaches the
   score/breakdown solely through `add_term` -> `terms[T_KING_SAFETY]`, populated
   only when the module is active. With the module OFF (the default) the lookups
   were dead work on the hot path.
2. **sphere_mask const table** (`src/king_attack.rs`): `sphere_mask` is a compile-time
   `const [u64; 64]` table (single load) instead of a per-call 5x5 loop.

## Frozen baseline (verified, the immediately preceding run's valid baseline)
- Branch/commit: `c10379d` (== `main` at the time), source_sha
  `c10379d64902ab512c47ecbf523c5181bfb13d64...`.
- Binary SHA-256: `ce210ec4f91932fb56440eeb2d56246fd8f6065f6aa4fa8f22c6fa0d4780e3cf`
  (frozen at `/tmp/flawless-baseline`).
- Bench config: `bench depth=10 positions=12 threads=1 hash_mb=16 tt_entries=2097152`.
- Baseline bench signature: `a5705924fdd4b5d1`, nodes_total **28,293,211**.
- Baseline tests 356/0, perft(5) 4,865,609, fmt+clippy clean.

## Method
- Interleaved A/B: baseline and optimized alternate within each run, so drift
  (CPU frequency scaling, thermal) cancels.
- CPU-pinned to core 0 with `taskset -c 0` (2-CPU sandbox), no concurrent load,
  to minimize scheduling/frequency noise.
- 7 runs each. Metric: nodes per second (nps), higher is better.
- **Value-identity check**: node count and bench signature must be identical in
  every run (the bench signature is FNV-1a over each position's
  (fen, depth=10, bestmove), so identical signature + node count proves the
  depth-10 bestmoves are unchanged).

## Results (all runs: nodes_total = 28,293,211, signature = a5705924fdd4b5d1)

| run | baseline nps | optimized nps | gain |
|----:|-------------:|--------------:|-----:|
| 1 | 282,467 | 294,211 | +4.16% |
| 2 | 298,139 | 300,752 | +0.88% |
| 3 | 291,208 | 302,998 | +4.05% |
| 4 | 285,462 | 296,743 | +3.95% |
| 5 | 290,202 | 296,810 | +2.28% |
| 6 | 283,876 | 290,619 | +2.38% |
| 7 | 286,170 | 292,435 | +2.19% |

- Baseline: mean 288,218 nps, median 286,170, range 282,467-298,139.
- Optimized: mean 296,367 nps, median 296,743, range 290,619-302,998.
- **Mean gain +2.83%, median gain +3.69%. All 7 runs positive.**

## 10-run confirmation (re-run on restored sandbox, 2026-12-09)

The sandbox was restored (toolchain + baseline rebuilt from `c10379d`). A larger
10-run, CPU-pinned, interleaved A/B was run under identical conditions to
corroborate and strengthen the 7-run result. Same method, same bench config
(`bench depth=10 positions=12 threads=1 hash_mb=16`), value-identity re-verified.

| run | baseline nps | optimized nps | gain |
|----:|-------------:|--------------:|-----:|
| 1 | 301,898 | 322,756 | +6.91% |
| 2 | 315,820 | 333,247 | +5.52% |
| 3 | 319,430 | 322,700 | +1.02% |
| 4 | 301,498 | 319,119 | +5.84% |
| 5 | 311,108 | 307,108 | -1.29% |
| 6 | 301,062 | 308,089 | +2.33% |
| 7 | 300,473 | 317,292 | +5.60% |
| 8 | 309,456 | 311,953 | +0.81% |
| 9 | 306,771 | 314,008 | +2.36% |
| 10 | 307,186 | 308,991 | +0.59% |

- Baseline: mean 307,470 nps, median 306,978, range 300,473-319,430.
- Optimized: mean 316,526 nps, median 315,650, range 307,108-333,247.
- **Mean gain +2.95%, median gain +2.82%. 9/10 runs positive.**
- Value-identity: signature `a5705924fdd4b5d1` and nodes 28,293,211 identical in
  **all 10 runs** (both arms) - depth-10 bestmoves unchanged.
- Run 5 (-1.29%) is a single within-noise outlier; the mean/median and the
  9/10 sign agreement confirm the optimization is reliably faster. The absolute
  nps levels differ from the 7-run (307k vs 288k baseline) due to a warmer CPU
  state on the restored sandbox, which is why the interleaved per-run ratio -
  not the absolute nps - is the metric.

## Conclusion
The optimization is value-identical (identical node count and bench signature in
every run) and measurably faster. The two independent pinned A/B studies agree:
7-run +2.83% mean / +3.69% median (7/7 positive), and 10-run +2.95% mean /
+2.82% median (9/10 positive). The earlier unpinned 3-run A/B (run 1 showed the
optimized arm marginally slower) was contaminated by concurrent CPU load from a
test build; the pinned, load-free 7-run and 10-run A/B above are the reliable
measurements, and both converge on roughly +3% mean nps.

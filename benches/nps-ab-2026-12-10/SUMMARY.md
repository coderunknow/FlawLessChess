# NPS A/B — lazy has_legal_move + mailbox + order-key precompute (2026-12-10)

## Question

Does the three-part hot-path restructure (lazy early-exit `has_legal_move`, O(1) mailbox
piece identification in make/unmake, precomputed colour-relative sort keys + gated
enemy-queen scan) make the engine faster **without changing any search value**?

## Arms (frozen BEFORE the runs)

| Arm | Commit | Binary SHA-256 |
|---|---|---|
| A (baseline) | `f2e2fe0b03dfdcdb32604f21749537da128c2db7` (main tip = PR #20 merge, pre-change) | `68beb57629da09a7364fa454b16036ae70af790d99ca6bf891a1d257c1cf189d` (`/home/user/baseline/flawless-f2e2fe0`) |
| B (candidate) | `78888ec` on `arena/3f17ca39-flawlesschess` (lazy has_legal_move + mailbox + order keys) | `dff91aa3f59ba3b1d8c3df634a5e70d42bb0b852c4a4c16f01440b1c46be9241` |

Both built with the pinned toolchain (rustc 1.100.1, `--release --locked`, `lto = "fat"`,
`codegen-units = 1`, no `-C target-cpu`). Baseline binary verified against the bench
fingerprint recorded before any change: signature `a5705924fdd4b5d1`, nodes 28,293,211.

## Configuration (identical for both arms)

`flawless bench` — fixed-depth-10 search over 12 fixed positions, 1 thread, 16 MB hash
(2,097,152 TT entries). Wall nps is taken from the bench output line itself. Hardware: the
2-vCPU sandbox (`docs/ENVIRONMENT.md`), idle during the runs.

## Min-noise protocol

`run_ab.sh` (committed here): 10 pairs, `taskset -c 0` both arms, within-pair order alternated
per pair (odd pair A→B, even pair B→A) to spread thermal/load drift. No other workload ran on
the machine during the measurement. **Value identity gate: every single run must report bench
signature `a5705924fdd4b5d1` and `nodes_total 28,293,211` or the run is void** (the script
exits non-zero on violation). Raw per-run outputs in `raw/`; machine-readable results in
`results.tsv`.

## Results — all 20 runs held value identity (signature + nodes identical to the baseline)

| Pair | A nps | B nps | Δ (B vs A) |
|---|---|---|---|
| 1 | 472,473 | 556,831 | +17.85% |
| 2 | 436,540 | 501,438 | +14.87% |
| 3 | 465,074 | 525,489 | +12.99% |
| 4 | 468,596 | 536,844 | +14.56% |
| 5 | 471,745 | 555,427 | +17.74% |
| 6 | 472,621 | 554,112 | +17.24% |
| 7 | 449,189 | 559,086 | +24.47% |
| 8 | 424,346 | 547,724 | +29.07% |
| 9 | 454,504 | 545,131 | +19.94% |
| 10 | 473,368 | 550,292 | +16.25% |

- **Mean delta +18.50%, median +17.49%, ratio-of-means +18.39%.**
- **10/10 pairwise wins** (min +12.99%, max +29.07%) — no negative pair, no outlier to explain.
- Mean nps: A 458,846 → B 543,237.

## Attribution (profile-search timers, instrumented build, before the change)

| Component | Share of instrumented run | Calls | ns/call |
|---|---|---|---|
| make + unmake | 22.8% | 366,959,319 | 66 (pair) |
| has_legal_move | 18.8% | 19,793,008 | 1012 |
| eval | 11.6% | 19,779,394 | 625 |
| everything else (movegen, ordering, TT, search logic + timer overhead) | ~47% | | |

The three landed optimizations attack the first two rows and part of the third's ordering
cost; eval (11.6%) is untouched and remains the largest measured headroom.

## Correctness on the final tree

Value identity (signature + node count) in every one of the 20 runs; suite 403/0 (2 new
tests); diftest 2321/0; fuzz-legal 8351/8351 (3 justified); UCI protocol 12/12; fuzz-uci
100/0; fen-extremes 200/0; perft-random 1044/0; python 42/42 (135 checks); perft(5)
4,865,609, perft(6) 119,060,324, Kiwipete perft(4) 4,085,603.

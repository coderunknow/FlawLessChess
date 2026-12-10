# NPS A/B — final candidate: lazy has_legal_move + mailbox + order keys + capacity 336 (2026-12-10)

## Question

Does the full session's hot-path restructure make the engine faster **without changing any
search value**? This is the merge-gating measurement: the final candidate tree
(`04699ec`) vs the frozen pre-change baseline, under the same min-noise protocol as
`benches/nps-ab-2026-12-10/` (which measured the intermediate tree without the capacity
change at +18.50%).

## Arms (frozen BEFORE the runs)

| Arm | Commit | Binary SHA-256 |
|---|---|---|
| A (baseline) | `f2e2fe0b03dfdcdb32604f21749537da128c2db7` (main tip = PR #20 merge, pre-change) | `68beb57629da09a7364fa454b16036ae70af790d99ca6bf891a1d257c1cf189d` (`/home/user/baseline/flawless-f2e2fe0`) |
| B (final candidate) | `04699ec` on `arena/3f17ca39-flawlesschess` (lazy has_legal_move + mailbox + precomputed order keys + enemy-queen gate + MOVE_LIST_CAPACITY 336) | `29c6a196a3e30d3106c0f6647c4c615b8caa3820d0075b69a0a19c154fa28884` |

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
| 1 | 473,839 | 606,469 | +27.99% |
| 2 | 461,288 | 596,469 | +29.31% |
| 3 | 459,831 | 581,460 | +26.45% |
| 4 | 463,076 | 596,256 | +28.76% |
| 5 | 465,521 | 602,887 | +29.51% |
| 6 | 467,588 | 597,150 | +27.71% |
| 7 | 467,666 | 586,073 | +25.32% |
| 8 | 461,182 | 595,119 | +29.04% |
| 9 | 458,486 | 589,692 | +28.62% |
| 10 | 464,956 | 595,549 | +28.09% |

- **Mean delta +28.08%, median +28.35%, ratio-of-means +28.08%.**
- **10/10 pairwise wins** (min +25.32%, max +29.51%) — no negative pair, no outlier; the
  4.2-point spread over 10 pairs shows a systematic, low-variance effect.
- Mean nps: A 464,343 → B 594,712.

## What landed between A and B (all value-identical, see DESIGN_LOG 2026-12-10)

1. Lazy `has_legal_move` — candidates probed as enumerated, first legal move wins (was: full
   pseudo-legal list materialised before the early-exit filter; 1012 → 573 ns/call instrumented).
2. `Position` mailbox `board: [u8; 64]` — O(1) moving/captured-piece identification in
   make/unmake and O(1) `piece_on`/`captured_piece`; mirror verified by `debug_check_invariants`.
3. Precomputed colour-relative tie keys in `order_and_score` (byte-identical order).
4. Quiescence enemy-queen scan gated on the flight budget (provably inert without budget).
5. `MOVE_LIST_CAPACITY` 512 → 336 — smallest provably sufficient capacity (generator bound
   ≤ 323 for accepted positions); ~34% less stack zero-fill per `MoveList::new()`, ~14M+ lists
   per bench run. Interim 4-pair probe vs the 512 build: +7.4% mean, 4/4 wins.

## Correctness on the final tree

Value identity (signature + node count) in every one of the 20 runs; suite 403/0 (2 new
tests); diftest 2321/0; fuzz-legal 8351/8351 (3 justified); UCI protocol 12/12; fuzz-uci
100/0; fen-extremes 200/0; perft-random 1044/0; python 42/42 (135 checks); perft(5)
4,865,609, perft(6) 119,060,324, Kiwipete perft(4) 4,085,603.

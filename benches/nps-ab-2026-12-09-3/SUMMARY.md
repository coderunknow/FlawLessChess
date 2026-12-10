# NPS A/B — one-List move generation (2026-12-09, third A/B of the session)

## Question

Does collapsing the two-`MoveList` pattern in `generate_legal` / `generate_legal_tactical`
(generate pseudo-legal into a fresh ~3.6 KiB list, then push survivors into a second fresh list)
into a single list with stable in-place compaction make the engine faster without changing any
search value?

## Arms (frozen BEFORE the runs)

| Arm | Commit / tree | Binary SHA-256 |
|---|---|---|
| A (baseline) | `f2e2fe0` merged main (tree `9b95c9e0`, == `eb7e091`) — the immediately preceding valid state | `9dfa3bb8d488abee651c2ce557c7d9b66177f929f0d8d4244d9e9d459d0f9ecf` (`/home/user/baseline/flawless-f2e2fe0`) |
| B (candidate) | this change (in-place compaction + random-walk equivalence fuzz test) | `94c021ef93b1bfd6fe33ad062b411a46a3bdeb95160635644cbe33c5c16691e0` |

Both built with the pinned toolchain (rustc 1.100.1, `--release --locked`, `lto = "fat"`,
`codegen-units = 1`).

## Configuration and min-noise protocol

Identical to `benches/nps-ab-2026-12-09-2/` (which documents the full rationale): `flawless bench`
fixed-depth-10 over 12 positions, 1 thread, 16 MB hash; `taskset -c 0` both arms; 10 pairs with
alternating within-pair order (odd A→B, even B→A); idle 2-vCPU sandbox; wall nps from the bench
line itself. **Value identity gate: every run must report signature `a5705924fdd4b5d1` and
`nodes_total 28,293,211`** (script exits non-zero otherwise). Raw outputs in `raw/`, per-run
numbers in `results.tsv`; rerunnable via `run_ab.sh`.

## Results — value identity held in all 20 runs

| Pair | A nps | B nps | Δ (B vs A) |
|---|---|---|---|
| 1 | 471,785 | 511,716 | +8.46% |
| 2 | 474,159 | 521,056 | +9.89% |
| 3 | 479,442 | 522,086 | +8.89% |
| 4 | 471,465 | 522,107 | +10.74% |
| 5 | 475,641 | 514,913 | +8.26% |
| 6 | 478,945 | 517,965 | +8.15% |
| 7 | 470,696 | 505,939 | +7.49% |
| 8 | 471,186 | 509,559 | +8.14% |
| 9 | 469,980 | 510,105 | +8.54% |
| 10 | 473,535 | 509,709 | +7.64% |

- **Mean delta +8.62%, median +8.36%, ratio-of-means +8.62%.**
- **10/10 pairwise wins** (min +7.49%, max +10.74%) — no negative pair.
- Mean nps: A 473,683 → B 514,516.

## What changed and why it is value-identical

`src/movegen.rs::generate_legal` and `generate_legal_tactical` each built TWO `MoveList`s per
call: `generate_pseudo_*` filled a fresh list (~3.6 KiB zero-init: 512 moves × 3 B + 512 scores
× 4 B), then the legality filter pushed survivors into a second fresh list. The filter is now a
**stable in-place compaction** of the pseudo list: identical generation order (so identical
move-ordering scores and search behaviour), one zero-init instead of two, and no per-survivor
`push` bookkeeping. Bench signature `a5705924fdd4b5d1` + 28,293,211 nodes unchanged; the
fast-path equivalence tests (hand-picked fixtures + the new seeded random-walk fuzz, 48 positions
× 4 windows) pin the generated sets and the quiescence values.

## Honest limits

Sandbox nps on 2 vCPUs; category-1 search-efficiency measurement (BENCHMARKING.md), not a
playing-strength claim. Value identity proves the tree is unchanged, so playing strength at any
fixed budget is unchanged by construction. This A/B is against the immediately preceding state
(`f2e2fe0`); the session's earlier A/B (`benches/nps-ab-2026-12-09-2/`, +4.98% vs `3836743`)
is a separate, independently valid measurement — the two must not be conflated into one run
pool; the composition (+~14% cumulative vs the session-start anchor) is an inference from two
multiplicative value-identical speedups, not a third measured A/B.

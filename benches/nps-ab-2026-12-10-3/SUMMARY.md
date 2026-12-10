# NPS A/B — per-node search restructure (2026-12-10, third measurement of the day)

## Question

Does this branch make the engine faster **without changing any search value**, measured against the
current `main` tip?

This is the merge-gating measurement for branch `arena/8916e2f0-flawlesschess`. It is **not** pooled
with the earlier measurements of 2026-12-10 (`nps-ab-2026-12-10/` +18.50% and
`nps-ab-2026-12-10-2/` +28.08%): those compared different trees against a different baseline
(`f2e2fe0`). Pooling them would mix incomparable measurements.

## Arms (frozen BEFORE the runs)

| Arm | Commit | Binary SHA-256 |
|---|---|---|
| A (baseline) | `b4ca6529d389bc4052aac915f498dca4f3d9487b` (`main` tip = PR #22 merge) | `6f963f00651570b291262b2672ea210d90ef60359d6817004f3d2299252bc5d3` (`/home/user/baseline/flawless-b4ca652`) |
| B (candidate) | this branch's tree (eval restructure + single-checker evasion prefilter + shared legality filter) | `d5ecf76d87e33bef297829ef6d973f256a4c9e30b2967f05d3885c5ea502208a` |

Both built with the pinned toolchain (rustc 1.100.1, `--release --locked`, `lto = "fat"`,
`codegen-units = 1`, no `-C target-cpu`). The baseline binary was verified against the bench
fingerprint recorded before any change: signature `a5705924fdd4b5d1`, nodes 28,293,211.

## Configuration (identical for both arms)

`flawless bench` — fixed-depth-10 search over 12 fixed positions, 1 thread, 16 MB hash
(2,097,152 TT entries). Wall nps is taken from the bench output line itself. Hardware: the
2-vCPU sandbox (`docs/ENVIRONMENT.md`), idle during the runs.

## Min-noise protocol

`run_ab.sh` (committed here): 8 pairs, `taskset -c 0` both arms, within-pair order alternated per
pair (odd pair A→B, even pair B→A) to spread thermal/load drift. No other workload ran on the
machine during the measurement. **Value identity gate: every single run must report bench signature
`a5705924fdd4b5d1` and `nodes_total 28,293,211` or the run is void** (the script exits non-zero on
violation). Raw per-run outputs in `raw/`; machine-readable results in `results.tsv`.

## Results — all 16 runs held value identity (signature + nodes identical to the baseline)

| Pair | A nps | B nps | Δ (B vs A) |
|---|---|---|---|
| 1 | 786,648 | 873,832 | +11.08% |
| 2 | 802,635 | 879,053 | +9.52% |
| 3 | 789,930 | 909,803 | +15.18% |
| 4 | 767,029 | 894,088 | +16.57% |
| 5 | 817,233 | 866,109 | +5.98% |
| 6 | 730,211 | 917,285 | +25.62% |
| 7 | 727,402 | 865,542 | +18.99% |
| 8 | 728,418 | 881,238 | +20.98% |

- **Mean delta +15.49%, median +15.87%.**
- **8/8 pairwise wins** (min +5.98%, max +25.62%) — no negative pair.
- Mean nps: A 768,688 → B 885,869.
- Reproducibility: the identical 8-pair protocol was run three times on this branch (two
  intermediate trees, one final) and returned +15.94%, +15.49% (median +15.87%) and +14.41% (6-pair
  variant) with 8/8 or 6/6 wins each time. Only the final run above is reported as the measurement.
- The pair-to-pair spread is a property of this 2-vCPU shared sandbox (see the noise note below),
  not of the change: both arms move together within a pair.

## Attribution (separate, deliberately not pooled with the number above)

An intermediate binary with **only** the evaluation restructure (no movegen change) was measured
against arm A with the same protocol (3 rotations × 6 pairs):

| Comparison | Median Δ | Wins |
|---|---|---|
| eval-only vs A | **+9.96%** | 6/6 |
| full tree vs A | +9.78% | 6/6 |
| full tree vs eval-only | −1.22% | 2/6 |

**Interpretation, honestly stated:** the evaluation restructure is the measured, reproducible win.
The move-generation work (shared legality filter + single-checker evasion prefilter) is
**value-identical but not measurably faster on this bench** — in that 3-arm run it was inside the
noise band (median −1.2%, 2/6). It is kept because it removes real work (see
`docs/SEARCH_PROFILE_2026-12-10.md` §2), not because a speedup was demonstrated; no claim is made
that it is faster.

## Noisiness of this sandbox (recorded so the protocol is not overstated)

The machine is a shared 2-vCPU container. Repeated runs of the *same* binary move by up to ~25%
(range 740K–1.03M nps for arm A across the day's runs), so a single before/after pair proves
nothing. Only interleaved, order-alternated, CPU-pinned pairs are used, and every claim above is a
pairwise statistic. Absolute nps numbers are sandbox-local and are not a performance rating.

## What landed between A and B (all value-identical, see DESIGN_LOG 2026-12-10 (5))

1. **Evaluation: per-term bookkeeping bypass** for the search path (`eval::search_total`). The
   per-term `(mg, eg)` vector is accumulated for every piece of every term on every evaluation,
   and under the identity weight set it reaches the total only through a plain sum — so the search
   takes a path that computes the same `mg`/`eg` totals without it. Tuner/`breakdown` paths keep the
   vector; any non-identity weight set falls back to the full breakdown.
2. **Evaluation: precomputed pawn geometry.** The neighbouring-file mask, the ahead-ranks mask and
   the passed-pawn span are looked up from tables built from the same scalar formulas (exhaustively
   pinned by tests) instead of recomputed per pawn per evaluation.
3. **Move generation: one shared legality filter.** `generate_legal` and `generate_legal_tactical`
   now share one `keeps_legal` + `LegalCtx` implementation instead of two copies of the same loop.
4. **Move generation: single-checker evasion prefilter.** While in check by exactly one piece, a
   non-king move whose destination is neither the checker nor a square between it and the king can
   never be legal, so it is dropped without make/unmake. En-passant destinations are exempt (the ep
   capture can remove the checker from its *side* square). See the comment in `keeps_legal` and the
   python-chess-verified fixtures in `movegen::legal_fast_path_tests`.

## Reproduce

```bash
./benches/nps-ab-2026-12-10-3/run_ab.sh     # 8 interleaved pairs, value-identity gated
```

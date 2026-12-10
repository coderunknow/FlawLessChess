# NPS A/B — quiescence fast-leaf restructure (2026-12-09, second session)

## Question

Does removing the dead move-generation work from quiescence's default node make the engine
faster **without changing any search value**?

## Arms (frozen BEFORE the runs)

| Arm | Commit | Binary SHA-256 |
|---|---|---|
| A (baseline) | `3836743404b67cfe4044346692e1f7419ee175a9` (main tip = PR #18 merge, pre-change) | `7aeb239f63c759c4e57a8b0106a64eaa4585ea4a5454a512281a0038f5c59187` (`/home/user/baseline/flawless-3836743`) |
| B (candidate) | working tree on `arena/bd4f1316-flawlesschess` (fast-leaf restructure) | `3d743f2e5f8d98c30c5b46cd1d7a3bdfe1d1bd37dacbaa02951bdec82c5af97b` |

Both built with the pinned toolchain (rustc 1.100.1, `--release --locked`, `lto = "fat"`,
`codegen-units = 1`, no `-C target-cpu`).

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
| 1 | 449,885 | 476,192 | +5.85% |
| 2 | 445,147 | 455,595 | +2.35% |
| 3 | 427,191 | 452,407 | +5.90% |
| 4 | 440,172 | 459,347 | +4.36% |
| 5 | 442,370 | 451,941 | +2.16% |
| 6 | 430,699 | 457,688 | +6.27% |
| 7 | 443,609 | 474,576 | +6.98% |
| 8 | 427,037 | 454,465 | +6.42% |
| 9 | 427,080 | 454,588 | +6.44% |
| 10 | 435,657 | 449,004 | +3.06% |

- **Mean delta +4.98%, median +5.88%, ratio-of-means +4.97%.**
- **10/10 pairwise wins** (min +2.16%, max +6.98%) — no negative pair, no outlier to explain.
- Mean nps: A 436,885 → B 458,580.

## What changed and why it is value-identical

`src/search.rs::quiesce_core` — quiescence is 89.8% of bench nodes (`docs/SEARCH_PROFILE_2026-12-04.md`,
re-measured this session: 25,439,199 of 28,293,211). The default node (not in check, no
queen-trap layer open, no inherited move list) historically generated its moves BEFORE the
stand-pat beta cutoff and fell back to the FULL legal generator when no capture existed (purely
to tell "no captures" from "terminal"). The restructured fast-leaf path reads the cheap,
exact answers first:

1. draws (insufficient material / in-tree repetition) — precedence unchanged (all three
   terminal outcomes a bare stalemate can hit return `DRAW_SCORE`);
2. `has_legal_move` (early-exit probe) for the mate/stalemate question;
3. stand-pat beta cutoff — now paid with **zero** move generation;
4. only nodes that actually search captures run the tactical generator (whose list is exactly
   the set the historical filter kept here).

Also: the queen-evasion scan (`is_attacked` per own queen) is skipped when the flight budget is
exhausted (its consumers are provably inert at 0), and `Position::is_repetition` early-exits at
the second hash match. The in-check / queen-layer / inherited-list nodes keep the historical
pipeline byte-for-byte.

## Instrumentation evidence (feature `profile-search`, zero production cost)

`flawless search-profile` reproduces **28,293,211 nodes exactly** (search-neutral
instrumentation). On the bench set:

- `q_fast_leaf = 15,947,292` = **62.7%** of the 25,439,199 qsearch nodes take the fast path;
- `q_standpat_cutoff = 11,380,254` = **71.4%** of fast-leaf nodes return at stand-pat with no
  generation at all (previously each paid ≥ one tactical generation, plus a full legal
  generation when no capture existed);
- `q_fast_search = 4,566,081` fast-leaf nodes searched the tactical list below the margin.

## Equivalence evidence beyond the A/B identity gate

- Bench signature `a5705924fdd4b5d1` + 28,293,211 nodes in every one of the 20 runs (same
  depth-10 scores, best moves and PVs over 12 positions).
- New test `fast_leaf_matches_the_historical_pipeline_on_identical_nodes`: the same nodes scored
  through the fast path and through the historical pipeline agree exactly (7 fixtures incl.
  stand-pat, capture chains, stalemate, dead position, both queen-scan shapes).
- New draw-precedence tests: insufficient material and repetition are read BEFORE stand-pat on
  the fast path (`fast_leaf_insufficient_material_draw_precedes_stand_pat`,
  `fast_leaf_repetition_draw_precedes_stand_pat`).
- Full suite 401/0 (397 pre-existing + 4 new); fmt + clippy (`--all-targets --all-features
  -D warnings`) clean.

## Honest limits

Sandbox nps on 2 vCPUs; the fixed bench set is a search-efficiency measurement (category 1 in
BENCHMARKING.md), NOT a playing-strength claim. Value identity proves the tree is unchanged,
so playing strength at any fixed budget is unchanged by construction.

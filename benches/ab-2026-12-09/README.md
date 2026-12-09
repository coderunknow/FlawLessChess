# Benchmark evidence — 2026-12-09 (quiescence in-check fix)

Config (identical for every run): `flawless bench` (fixed depth 10, 12 positions, 16 MB TT,
single thread), release build with `lto=fat`, `codegen-units=1`, Rust 1.99.0 (the only toolchain
available offline in this sandbox; the pinned 1.100.1 is not published to the reachable npm
registry), 2 vCPU sandbox, runs executed sequentially with no other load.

- Baseline: commit `715b4252e6c855d3cff400d6cfe58fb81ba0f2b9` (`main`, base of this branch).
- Final: this branch, `src/search.rs` in-check fix (+ tests, anchor pin update).

| run | build | nps | wall (s) | nodes | bench signature |
|---|---|---|---|---|---|
| 1 | baseline | 383,068 | 73.08 | 27,995,922 | a5705924fdd4b5d1 |
| 1 | final | 379,511 | 74.55 | 28,293,211 | a5705924fdd4b5d1 |
| 2 | baseline | 369,576 | 75.75 | 27,995,922 | a5705924fdd4b5d1 |
| 2 | final | 378,382 | 74.77 | 28,293,211 | a5705924fdd4b5d1 |

Mean nps: baseline 376,322; final 378,947 (+0.7%, inside the ±4% run-to-run spread of the
baseline). Node count +1.06% (correct evasion search in check). Best moves: identical in all runs.

Files: `ab_clean_base_vs_final.summary.txt` (the table above, machine-written),
`ab2_*.txt` (raw bench output), `ab_intermediate_*` (an earlier candidate with an extra
`has_legal_move` change, reverted; same conclusion), `abl_ka.txt` / `abl_all.txt`
(ablation diagnostics, `FLAWLESS_ABLATE`; they change the search, so they measure cost only).

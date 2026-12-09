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

## Second A/B: fast legal move path (`generate_legal`)

Same config. `fix2` = the in-check fix (previous commit). `fix3` = `fix2` + the non-pinned fast path
in `generate_legal` (`src/movegen.rs`). Two alternating runs each, idle machine.

| run | build | nps | wall (s) | nodes | bench signature |
|---|---|---|---|---|---|
| 1 | fix2 | 380,058 | 74.44 | 28,293,211 | a5705924fdd4b5d1 |
| 1 | fix3 | 439,363 | 64.40 | 28,293,211 | a5705924fdd4b5d1 |
| 2 | fix2 | 389,057 | 72.72 | 28,293,211 | a5705924fdd4b5d1 |
| 2 | fix3 | 438,522 | 64.52 | 28,293,211 | a5705924fdd4b5d1 |

Mean nps: fix2 384,558; fix3 438,943 (**+14.1%**). Node count and best moves identical (the fast path
is value-identical by construction and by test). Also `flawless perft 4` (Kiwipete) 0.200 s -> 0.094 s.
Files: `ab3_fastlegal_summary.txt`, `ab3_*.txt`.

## Correction (2026-12-09 12:45 UTC)
The Kiwipete perft timing "0.200 s -> 0.094 s" quoted above was not backed by a logged run and is retracted.
Measured values are in `perft_kiwipete_ab.txt`: base 0.249-0.261 s, head 0.111-0.115 s, same node count.

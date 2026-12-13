# NPS A/B — 2026-12-13: per-entry quiet-layer budget (F-2026-12-13-a) + UCI features

## Question

Does the quiescence quiet-layer budget (plus the `go perft` / `Book File` / option work on
the same branch) change throughput **without changing any search value**? Value identity is
the gate: the bench signature AND node total must be untouched in every run.

## Frozen baseline (this run's A arm)

| Arm | Commit | Binary SHA-256 |
|---|---|---|
| A (baseline) | `c0ae9db850c9d1dbe1f5b3e7a8c6aff7019d7024` (= `main` tip at branch time, PR #30 merge) | `056ff93002f4000d7acb154bd40c517d178fdd2883b0ef50539cb9f3a9a39d80` (`/home/user/baseline/flawless-c0ae9db`) |
| B (candidate) | `947d9be` on `arena/4200f794-flawlesschess` (fix `25e0707` + features `947d9be`) | `922229648402b77ab028adf69ce12dfddd6b10b8b4c3c5e232e5eebaac6278eb` (`target/release/flawless`) |

Both built with the pinned toolchain (rustc 1.100.1, `cargo build --release --locked`).
Baseline verified against the recorded fingerprint **before** any change: signature
`3bf8b925538adbe2`, 49,989,600 nodes at depth 10 over the 12 fixed bench positions.

## Configuration (identical for both arms)

`flawless bench` — fixed-depth-10 search over 12 fixed positions, 1 thread, 16 MB hash
(2,097,152 TT entries). Wall nps is the bench's own output line. 2-vCPU sandbox
(`docs/ENVIRONMENT.md`), idle during the runs (docs work only).

## Min-noise protocol

`run_ab.sh` (copied from `nps-ab-2026-12-12` with the anchor constants updated to
`3bf8b925538adbe2` / `49989600`): `taskset -c 0` on both arms, within-pair order alternated
(odd pair A→B, even pair B→A). **Every run must report the frozen signature and node total,
or the script exits non-zero and the whole measurement is void.** All 20 runs passed the
gate. Raw per-run output in `raw/`; machine-readable results in `results.tsv`.

## Results — all 10 pairs held value identity (signature + nodes identical to baseline)

| Pair | Order | A nps | B nps | Δ (B vs A) |
|---|---|---|---|---|
| 1 | A→B | 963,597 | 954,741 | −0.92% |
| 2 | B→A | 932,168 | 964,847 | +3.51% |
| 3 | A→B | 950,965 | 975,870 | +2.62% |
| 4 | B→A | 996,161 | 981,636 | −1.46% |
| 5 | A→B | 980,318 | 954,186 | −2.67% |
| 6 | B→A | 962,840 | 936,945 | −2.69% |
| 7 | A→B | 947,235 | 944,661 | −0.27% |
| 8 | B→A | 909,447 | 936,395 | +2.96% |
| 9 | A→B | 943,973 | 949,764 | +0.61% |
| 10 | B→A | 907,104 | 922,686 | +1.72% |

**Mean +0.34%, median +0.17%, 5/10 pairwise wins (min −2.69%, max +3.51%).**

## Reading this run

The spread (−2.69% … +3.51%) is this box's run-to-run noise (±2–3% between identical
arms; see the ±1–2% A-arm drift noted in `nps-ab-2026-12-12/README.md`), and the mean sits
inside it: **the honest claim is "throughput unchanged within noise, value-identical"** —
no speedup is claimed for this branch. That is the expected result: the budget adds one
`u32` compare per quiescence node and one increment on the ~18% of qsearch nodes that open
a quiet layer; the features (`go perft`, `Book File`, options) are off the search path
entirely.

The value-identity claim is the strong one: signature `3bf8b925538adbe2` **and**
49,989,600 nodes in all 20 runs, i.e. the search tree is byte-for-byte the baseline's.

## Correctness gates for this branch

- `cargo test --release --locked`: 467 tests, 0 failures (453 → 467; new files
  `tests/quiescence_budget.rs`, `tests/go_perft_uci.rs` plus book/uci additions).
- `cargo fmt --all -- --check` clean; `cargo clippy --release --all-targets -- -D warnings`
  clean.
- Bench identity exact (above); perft(5) 4,865,609 / perft(6) 119,060,324 unchanged.
- Pathology regression: `go depth 1` on `4NQ2/NP3n1P/1NP2q1b/Qq1rp1N1/r2b2k1/1p3p2/6N1/bK6
  b q - 0 1` answers in 8.4 s / 9,572,710 nodes (was >60 s / 348 M), bestmove `b5d3`
  (python-chess: mate in 2), pinned in `tests/quiescence_budget.rs`.

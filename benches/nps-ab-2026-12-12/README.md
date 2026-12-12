# NPS A/B — 2026-12-12: lazy MoveList, packed ordering, single king-attack scan

## Question

Do the 2026-12-12 hot-path changes make the engine faster **without changing any search
value**? Value identity is the gate: the bench signature and node total must be untouched in
every single run, because the changes are re-structures, not search changes.

## Frozen baseline (this run's A arm)

| Arm | Commit | Binary SHA-256 |
|---|---|---|
| A (baseline) | `96475424b45c4385f21981710ed81bc1f272b093` (= `main` tip at branch time; PR #26 merge) | `20c95106006e4b14ede35b51b029c684bcbceca70f7739aac7382a26c5b2d156` (`/home/user/baseline/flawless-9647542`) |
| B (candidate) | `239a339` on `arena/2b85426b-flawlesschess` | `a759a69e77d51b286a31f19021934bb5385c52a2c620857843afc519a180f67a` (`/home/user/baseline/flawless-239a339`) |

Both built with the pinned toolchain (rustc 1.100.1, `--release --locked`, `lto = "fat"`,
`codegen-units = 1`). Baseline verified against the recorded fingerprint **before** any change:
signature `a5705924fdd4b5d1`, 28,293,211 nodes at depth 10 over the 12 fixed bench positions.

## Configuration (identical for both arms)

`flawless bench` — fixed-depth-10 search over 12 fixed positions, 1 thread, 16 MB hash
(2,097,152 TT entries). Wall nps is the bench's own output line. 2-vCPU sandbox
(`docs/ENVIRONMENT.md`), idle during the runs.

## Min-noise protocol

`run_ab.sh`: `taskset -c 0` on both arms, within-pair order alternated (odd pair A→B, even
pair B→A). **Every run must report signature `a5705924fdd4b5d1` and `nodes_total 28,293,211`,
or the script exits non-zero and the whole measurement is void** (`run_ab.sh` enforces this,
`summarize.py` produces the paired statistics). Raw per-run output in `raw/`; machine-readable
results in `results.tsv`.

## What changed

1. **`MoveList` no longer zero-fills.** Storage is `MaybeUninit`; only `[0, len)` is
   initialised, and the accessors hand out typed slices over that prefix. Removes a ~2.3 KiB
   memset from every `MoveList::new()` (a generate_legal call, and every quiescence node that
   opens a quiet layer). Measured in isolation: `generate_pseudo_legal` 232 → 110 ns/call,
   `generate_legal_tactical` 227 → 126 ns/call.
2. **`order_and_score` packs one `u64` per candidate** `(score, complemented colour-relative
   tie key, move)` and sorts the words. `(word >> 15)` is monotone in "better move", so one
   unsigned comparison replaces the three-array comparison chain, and the per-call
   `[0u32; MOVE_LIST_CAPACITY]` key fill disappears. Order is byte-identical (S-14 tie rule
   preserved by complementing the key).
3. **One king-attack scan instead of three.** `build_legal`, `build_legal_tactical` and
   `has_legal_move_inner` each ran `is_attacked` plus two `attackers_to` scans of the same
   king square. `KingCheckFacts` runs one `attackers_to` and derives attacked / double-check /
   single-check-ray from the set.

## Results — all 10 runs held value identity (signature + nodes identical to the baseline)

| Pair | A nps | B nps | Δ (B vs A) |
|---|---|---|---|
| 1 | 826,132 | 876,533 | +6.10% |
| 2 | 842,521 | 895,552 | +6.29% |
| 3 | 835,176 | 894,630 | +7.12% |
| 4 | 838,064 | 904,591 | +7.94% |
| 5 | 833,689 | 907,638 | +8.87% |

**Mean +7.26%, median +7.12%, 5/5 pairwise wins (min +6.10%, max +8.87%).**

## Correctness gates for this change

- `cargo test --release --locked`: 415 tests, 0 failures.
- `cargo fmt --all -- --check` clean; `cargo clippy --release --all-targets -- -D warnings` clean.
- Perft gates unchanged: perft(5) 4,865,609, perft(6) 119,060,324, Kiwipete perft(4) 4,085,603.
- Bench signature and node total identical (28,293,211) in every one of the 10 A/B runs above,
  which is the strongest available value-identity check for a pure re-structure.

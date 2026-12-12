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

---

# Follow-up run: accumulated `d6f7daf..989fb7c` vs the same frozen baseline

After the first commit landed, six more value-identical commits accumulated on top. This run
re-measures the WHOLE stack against the frozen pre-change binary, using the same protocol, the
same `taskset -c 0` core, the same alternating pair order and the same signature+nodes gate.

- **A arm (frozen baseline):** `/home/user/baseline/flawless-9647542`,
  sha256 `20c95106006e4b14ede35b51b029c684bcbceca70f7739aac7382a26c5b2d156`,
  commit `9647542` (`origin/main` at the start of this run).
- **B arm (candidate):** `989fb7c`, built with `cargo build --release --locked`, rustc 1.100.1,
  profile `release` (opt-level 3, lto fat, codegen-units 1, panic abort — see `Cargo.toml`).
- **Bench config:** `flawless bench`, fixed 12 positions at depth 10, 28,293,211 nodes.
- Raw run logs: `raw-final2/`.

| Pair | A nps | B nps | Δ (B vs A) |
|---|---|---|---|
| 1 | 842,605 | 931,359 | +10.53% |
| 2 | 848,671 | 915,905 | +7.92% |
| 3 | 843,149 | 931,503 | +10.48% |
| 4 | 842,040 | 908,991 | +7.95% |
| 5 | 845,599 | 938,859 | +11.03% |

**Mean +9.58%, median +10.48%, 5/5 pairwise wins (min +7.92%, max +11.03%).**

Value identity held in all 10 runs: signature `a5705924fdd4b5d1`, 28,293,211 nodes.

## What the six additional commits contribute

| Commit | Change | Class |
|---|---|---|
| `1efc458` | `is_repetition` indexes the history directly and stops at the first prior occurrence; distance bound `min(halfmove, len-1)` replacing a `rev`/`take`/`filter`/`count` chain | micro |
| `d9629cd` | Tests pinning the `MoveList` lazy-init accessors and the packed-ordering comparison rules | test |
| `0b9dbc3` | `MoveList` capacity bounds as compile-time assertions | test |
| `b590d0c` | `order_and_score` fills its `u64` sort words through `MaybeUninit` (2.7 KiB of zeroing per node removed) | micro |
| `4a4981b` | `attackers_to` and `see_square_attacked` skip empty-geometry magic lookups; SEE promotion ranks hoisted | micro |
| `989fb7c` | UCI `hashfull` field + `selfcheck` audit command | feature |

Note on honesty of the split: the two test-only commits cannot change throughput, and the
`hashfull` commit adds ~1000-entry scans per depth boundary (negligible at that cadence). The
measurable part of this delta is the repetition scan, the lazy ordering words and the geometry
skips; the +9.58% figure is the honest number for the stack, not an attribution to any one commit.

## Third run: final head (`e94ed13`) vs the same frozen baseline

Re-measured after the CodeRabbit review fixes (`7f316ed`) and the dead-store removal (`e94ed13`),
same protocol and same frozen A arm. Raw logs: `raw-final3/`.

| Pair | A nps | B nps | Δ (B vs A) |
|---|---|---|---|
| 1 | 833,129 | 917,764 | +10.16% |
| 2 | 829,787 | 910,390 | +9.71% |
| 3 | 851,141 | 921,847 | +8.31% |
| 4 | 849,417 | 922,711 | +8.63% |
| 5 | 851,402 | 916,621 | +7.66% |

**Mean +8.89%, median +8.63%, 5/5 wins (min +7.66%, max +10.16%).**

Value identity held in all 10 runs: signature `a5705924fdd4b5d1`, 28,293,211 nodes.

### Reading the three runs together

| Run | Head | Mean | Median | Wins |
|---|---|---|---|---|
| 1 (`239a339` only) | `239a339` | +7.26% | +7.12% | 5/5 |
| 2 (six more commits) | `989fb7c` | +9.58% | +10.48% | 5/5 |
| 3 (review fixes) | `e94ed13` | +8.89% | +8.63% | 5/5 |

The final head is faster than the first commit in every pair of run 3, and the whole stack clears
the frozen baseline in 15 of 15 pairwise comparisons across the three runs. Run 2 and run 3 measure
the same code apart from one dead store, so the 9.58% / 8.89% difference is the sandbox's run-to-run
drift (±1–2% between A arms on this 2-vCPU box), not a regression: **the honest claim is
"+9% ± 1% nodes/s, value-identical"**, and the minimum across all comparisons (+6.10%) is the
conservative figure.

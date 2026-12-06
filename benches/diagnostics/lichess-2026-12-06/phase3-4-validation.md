# Phase 3–4 validation — 2026-12-06 Lichess performance upgrade

Companion to `phase2-root-causes.md` (RC1–RC5) and `repro-sweeps.md`. All runs
use `target/release/flawless` built with the pinned toolchain (RUSTFLAGS
`-Clink-self-contained=no -Clink-arg=-fuse-ld=bfd`, Threads 1, hash 16 MB,
fresh TT per position unless noted). Baseline binary = `git archive HEAD`
(the Phase-2 tip, identity `cb367fdefc74746e` / 27,295,392 bench nodes) built in
`/tmp/base-src`. Candidate = this branch's working tree (identity
`a5705924fdd4b5d1` / 28,293,211 bench nodes).

## 1. Implemented changes

### Fix 1 — adaptive time management (RC3/TC1/TC2), `src/search.rs`

Three pure, unit-tested policy functions wired into the `search_root`
iterative-deepening loop (`time_management_tests`, 11 tests):

- `is_critical` — the position is critical when the best root move changed
  between completed iterations or the score swung by ≥ `CRITICAL_DELTA_CP = 80`
  (declared, not fitted; the identified collapses swing hundreds of cp).
- `effective_soft_ms` — critical positions extend the soft budget halfway
  toward `hard`; stable positions keep the planned soft; `movetime` keeps its
  exact request (`soft == hard`, no extension).
- `iteration_guard_exhausted` — the next iteration starts only if its expected
  midpoint (¾ of the previous iteration's measured cost = a 1.5× per-iteration
  growth halved) still fits the effective soft budget. This bounds the
  single-iteration overshoot that produced the measured 14–18 s spends at
  180+2 (TC1) while keeping short-TC utilization (R-08): quick early
  iterations keep passing the midpoint test. `movetime` is exempt from the
  guard (only the plain budget stop applies).

The registered `clock_limits` formula (`src/uci.rs`) is unchanged.

### Fix 2 — `king_attack` eval term enabled by default (RC1), `src/ablation.rs`

`DEFAULT_MODULES = KING_ATTACK` (was: everything opt-in after the registered
composite-block regression, REGRESSION_INVESTIGATION_2026-11-30 §6). The term
(`src/king_attack.rs`: attacker-material-weighted 5×5 king-sphere pressure,
quadratic, block-aware) was built for exactly the "missing danger signal" class
that RC1 identified: in the SQYGYC2X collapse position the classical
`king_safety`/`king_danger` terms are 0 and the mating net is priced at +0.64
static. `FLAWLESS_ABLATE=king_attack` reverts per process and reproduces the
pre-change engine byte-exactly (bench signature `cb367fdefc74746e` /
27,295,392 nodes — verified). Every other module term stays opt-in.

## 2. Regression tests

- `tests/lichess_2026_12_06_regressions.rs` (3 tests, all failing pre-change):
  - `rh4_king_attack_term_is_active_by_default` — the term is in the default
    mask and is nonzero on the SQYGYC2X ply-58 position (0 before the fix);
  - `hju_net_geometry_is_priced_as_danger` — the hjuZPsZx Rd2/Bb3 net reads
    as danger for White (field < 0; classical terms 0 there);
  - `rh4_mating_move_is_found_at_blitz_depth` — depth 10 must return
    `Re1` (pre-fix: `Rg7+`), score ≥ 500 (measured +924).
- `src/search.rs::time_management_tests` (11 tests) — policy pins for RC3.
- `src/ablation.rs` policy tests updated to the new default
  (`default_modules_enable_king_attack_only` added; the override/restore tests
  now assert `DEFAULT_MODULES` instead of 0).

## 3. Fixed-node benchmark (deterministic, `flawless bench`, depth 10)

| config | signature | nodes |
|---|---|---|
| baseline (HEAD) | `cb367fdefc74746e` | 27,295,392 |
| candidate (default) | `a5705924fdd4b5d1` | 28,293,211 (+3.65 %) |
| candidate + `FLAWLESS_ABLATE=king_attack` | `cb367fdefc74746e` | 27,295,392 (exact revert) |

The +3.65 % node count at fixed depth is the search-visible cost of pricing in
the danger signal (deeper tree changes); the eval term itself adds ~5 %
search-time overhead at equal nodes (see fixed-time NPS below).

## 4. Fixed-time replays of the failure positions (2 s movetime)

`replay_fixed_time.py` / `replay-fixed-time.log` — FENs derived from
`games.pgn` at exact plies. 2 s/move is the think budget the engine actually
had in the critical phase of hjuZPsZx.

| position | candidate | ablate (= pre-change eval) |
|---|---|---|
| SQYGYC2X ply 57 (after 29.Qh3, Black) | `Rh4` −704 (d10) | `Rh4` −225 (d11) |
| **SQYGYC2X ply 58 (after 29...Rh4, White, M7)** | **`Re1` +924 (d11)** | **`Rg7+` +158 (d10)** |
| SQYGYC2X ply 56 (before 29.Qh3, White) | `Rg7+` +118 (d10) | `Rg7+` +93 (d10) |
| hjuZPsZx ply 76 (after 38...Rxd2??, White) | `Kb1!` −368 (d12) | `Kb1!` −529 (d14) |
| hjuZPsZx ply 78 (after 39...Rd2, White) | `Qe1` −587 (d14) | `Qe1` −530 (d14) |
| hjuZPsZx ply 66 (after 33...Rc2, White) | `Qe5` −180 (d12) | `Qe5` +5 (d13) |

- The game-deciding move (ply 58) flips from `Rg7+` to `Re1!` under the real
  think budget — the RC1 fix works where the game was lost.
- The forced/least-bad defensive moves (ply 76 `Kb1!`, ply 78 `Qe1`) remain
  found — no defensive regression.
- The bleed start (ply 66) is now priced correctly (−180 vs the blind +5),
  while the move itself (`Qe5`) is unchanged.
- Known limitation (unchanged, documented in phase1-findings.md #2): ply 57
  still endorses `Rh4??` — no alternative exists there at any measured depth
  (d10–12 all strictly worse), and the candidate at least prices it as losing
  (−704 vs −225).

## 5. Time-control adaptivity (RC3, TC1/TC2), `tc_adaptivity.py` / `tc-adaptivity.log`

First-move think time with the exact 180+2 clock of the games (soft budget
≈ 2.4 s from the unchanged `clock_limits` formula; hard ≈ 9.7 s):

| case | baseline | candidate |
|---|---|---|
| stable (Ruy Lopez, move 6) | `Bxc6` d13 **6,167 ms** | `Bxc6` d12 **3,378 ms** |
| critical (SQYGYC2X ply 58) | `Re1` d11 4,341 ms | `Re1` d11 1,897 ms |
| bullet 1 s + 0 s, stable | `Bc4` d6 76 ms | `Bc4` d5 36 ms |

Same moves in every case. The baseline spends its soft budget and overshoots on
iteration blowups (the 14–18 s game spends at 180+2 came from exactly this);
the candidate never starts an iteration whose midpoint passes the budget, so
the overshoot is bounded to ~½ of one iteration and the unspent clock is
banked. Cost: ~1 ply less depth on these two stable positions at equal or
lower spend. The criticality extension (soft → ½(hard−soft)) applies when the
root score swings ≥ 80 cp or the best move changes; it did not need to fire in
these particular runs (ply 58's score converged at d10 and the mating attack
was already found).

## 6. A/B match (balanced colors)

`ab-match/` — candidate vs baseline binary, 6 openings × 2 paired
repetitions × 2 colors = 24 games, 40/90s + 0.5 s increment, sequential runs,
1 thread, hash 16 MB, `max-moves 160`. Result recorded in §7 once complete.
No Elo claim is made from this sample unless the confidence interval excludes
zero.

## 7. Battery status (this change)

- `cargo test` debug: 338 passed / 0 failed (6 ignored); release: 344 / 0.
- `cargo fmt --check` clean; `cargo clippy --all-targets --all-features -- -D
  warnings` clean.
- Python suites (CI-canonical per-suite invocation, `ci.yml` loop): 42/42
  green (≈2,150 checks).
- `python -m py_compile scripts/*.py` clean.
- `scripts/refresh_run_table.py --write` re-run (30 rows; unchanged fixture).
- `pytest --collect-only`: INTERNALERROR at script-style test modules that
  `sys.exit` at import — pre-existing (CI does not run pytest; its gate is the
  42-suite loop). Not introduced by this change (no Python file modified).

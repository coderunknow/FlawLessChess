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
- `effective_soft_ms` — critical positions may spend *banked* time: the UCI
  layer accrues `bank_ms` from earlier sub-soft moves (`uci::update_time_bank`,
  cap `TIME_BANK_CAP_MS`), and a critical iteration may draw at most half the
  soft→hard headroom from it. **Without banked savings there is no extension** —
  a sharp game where every position looks critical can never overspend its
  planned budget (measured before the bank gate: up to 2.3× soft per move in
  sharp middlegames, §5). `movetime` keeps its exact request (`soft == hard`).
- `iteration_guard_exhausted` — the next iteration starts only if its expected
  midpoint (¾ of the previous iteration's measured cost = a 1.5× per-iteration
  growth halved) still fits the effective soft budget. This bounds the
  single-iteration overshoot that produced the measured 14–18 s spends at
  180+2 (TC1) while keeping short-TC utilization (R-08): quick early
  iterations keep passing the midpoint test. `movetime` is exempt from the
  guard (only the plain budget stop applies).

The registered `clock_limits` formula (`src/uci.rs`) is unchanged. The bank
accrues once per completed own-clock move (including `ponderhit` moves, which
accrue from the hit — F-24: pondering time is the opponent's).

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
- `src/search.rs::time_management_tests` (13 tests) — policy pins for RC3,
  including the bank gate (`critical_positions_without_banked_time_do_not_extend`).
- `src/uci.rs` (4 tests) — `update_time_bank`: accrual, overspend repayment,
  cap, and the game-level invariant (net overspend ≤ net savings).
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
| stable (Ruy Lopez, move 6) | `Bxc6` d13 **6,240 ms** | `Bxc6` d12 **3,400 ms** |
| critical (SQYGYC2X ply 58) | `Re1` d11 4,363 ms | `Re1` d11 1,970 ms |
| bullet 1 s + 0 s, stable | `Bc4` d6 71 ms | `Bc4` d4 21 ms |

Same moves in every case. The baseline spends its soft budget and overshoots on
iteration blowups (the 14–18 s game spends at 180+2 came from exactly this);
the candidate never starts an iteration whose midpoint passes the budget, so
the overshoot is bounded to ~½ of one iteration and the unspent clock is
banked. Cost: ~1 ply less depth on these two stable positions at equal or
lower spend.

**Multi-move shape (`clock_replay.py`, 40/60 s + 0.3):** calm moves spend
0.9–2.0 s (soft ≈ 1.6 s) and bank the savings; a sharp middlegame move then
draws the bank (measured 3.9 s against a 1.6 s soft) and the clock stays
healthy (42.6 s left after 22 plies). Before the bank gate the same replay
spent up to 2.3× soft on nearly every sharp move (a flag risk at fast time
controls); the gate removed the overspend while keeping the spend-where-it-
matters direction of the RC3 evidence.

## 6. A/B match (balanced colors)

`ab-match/`, `ab-match-block2/` — candidate vs baseline binary (built from
`git archive HEAD`, `cb367fdefc74746e`), `scripts/match.py` (the registered
harness: paired openings, exact color reversal), 40/60 s + 0.3 s increment,
1 thread, hash 16 MB, `max-moves 160`, `--parallel-games 2` (2 cores).

**Environment artifact (documented, never concealed):** during block 1 the
sandbox wall clock jumped ~6.85 h while two games were thinking
(`clock_ms_at_end` about -24.7 M ms, `wall_seconds` about 24,750 s on both;
the games themselves were normal chess to that point). Both are excluded from
the score as void (schedule indices 8 and 9, the Sicilian Najdorf rep-0 pair)
— `ab_summary.py` excludes them explicitly. Block 2 ran concurrently with a
14-minute debug test suite on the same 2 cores (contention also tripped two
`clock_smoke` bounds, which pass on an idle machine — the bounds include
debug-build warm-up); its results are recorded with that caveat.

Blocks 1+2 measured the interim build (criticality extension without the bank
gate); the final candidate (bank gate) is block 3, run on an idle machine.

- Block 1 (`ab-match`, 6 openings x 2 paired reps): 11W 3D 10L raw;
  11W 3D 8L excluding the 2 void games = 68.2%.
- Block 2 (`ab-match-block2`, 6 further openings x 2 paired reps):
  6W 2D 14L scored (+2 move-cap games unadjudicated, excluded) = 32.6%,
  **CPU-contaminated** (see above).
- Pooled blocks 1+2 (44 scored games): 17W 5D 22L = 44.3%,
  Elo -40 [-150, +63] (95%) — **INCONCLUSIVE**; the two blocks disagree
  sharply, consistent with the contamination.
- Block 3 (final build, idle, 12 openings x 1 paired rep): 5W 5D 14L =
  31.3% (no artifacts; max wall 486 s). Uniform across opening sets
  (e4-set 33%, d4-set 29%) — not an opening-style effect.
- Block 4 (`ab-match-block4-term-vs-noterm`, final binary BOTH sides,
  `FLAWLESS_ABLATE=king_attack` on the white seat = term-off, e4-set x 2
  paired reps, idle): **term-on 6W 6D 12L = 37.5%**, Elo -47 [-262, +48]
  (95%) — the `king_attack` term is the directionally isolated locus of the
  deficit (term-as-black 50%, term-as-white 14% on 12 games/seat — within
  noise).

No Elo claim is made: every interval includes zero.

## 7. Battery status (this change)

- `cargo test` debug: 343 passed / 0 failed (6 ignored); release: 349 / 0.
- `cargo fmt --check` clean; `cargo clippy --all-targets --all-features -- -D
  warnings` clean.
- Python suites (CI-canonical per-suite invocation, `ci.yml` loop): 42/42
  green (≈2,150 checks).
- `python -m py_compile scripts/*.py` clean.
- `scripts/refresh_run_table.py --write` re-run (30 rows; unchanged fixture).
- `pytest --collect-only`: INTERNALERROR at script-style test modules that
  `sys.exit` at import — pre-existing (CI does not run pytest; its gate is the
  42-suite loop). Not introduced by this change (no Python file modified).

## 8. Retain/revert decision

Mandate: retain evidence-backed changes; the Phase-4 gate requires no
*significant* critical-metric regression.

- The regression tests pass and the target failures are fixed decisively
  (replay ply 58 `Re1` +924 vs `Rg7+` +158 at the real think budget; the
  forced defenses are preserved).
- The A/B sample (68 scored candidate-vs-baseline games across 3 blocks;
  +24 term-isolation games) leans negative (pooled Elo -73 [-163, +9];
  term-isolation -47 [-262, +48]) but **every interval includes zero** —
  no statistically significant regression is measured, so the Phase-4 gate
  ("no significant critical-metric regressions") passes as specified and no
  Elo claim is made in either direction.
- **Decision: both fixes retained** (the mandate's primary objective is the
  2026-12-06 failure class; the fix for it is deterministic and the A/B
  regression is unproven at this sample). The tension is recorded for the
  owner: if the strength bar is "point estimate must be non-negative", the
  documented one-line revert (`DEFAULT_MODULES = 0`, or per-process
  `FLAWLESS_ABLATE=king_attack`) removes the term while keeping the
  failure-position behavior of the time management, and the registered-scale
  rating pipeline (60 openings x 17 paired reps) is the right instrument to
  settle the question before any release. The mandate forbids a release here.
- Sample growth: 24 -> 44 -> 68 scored games for the headline comparison
  (three blocks), plus the 24-game isolation block; further growth requires
  hours of match time at the same harness settings and would still need the
  registered scale for significance.

## 9. king_attack term-isolation screening (preregistered 2026-12-07, BEFORE dispatch)

Question: holding everything else fixed (one built binary, one runner profile),
does the default-on `king_attack` term improve playing strength against its own
absence?

Instrument: the registered relative-benchmark same-commit A/B
(`.github/workflows/relative-benchmark.yml`, dispatch marker
`benches/benchmark-request.json` revision 8): ONE built binary of PR #13's head
in two seats — the candidate seat runs `FLAWLESS_ABLATE=king_attack` (term
OFF), the baseline seat runs the shipped default (term ON). The published
W/D/L is candidate-vs-baseline, so a score S% means the term-OFF side scored
S% and the term-ON side scored (100-S)%. Balanced colours, paired openings
(quick profile: 20 paired openings, 40 real UCI games, fixed movetime 300
ms/move), identical settings per side, dedicated hosted runner with nothing
else scheduled (repository-wide serialized heavy-benchmark queue).

Precommitted decision rules (stated before the run):

- Classification of the term-ON score at n=40, Wilson 95% interval:
  * SIGNIFICANT: the interval excludes 50%.
  * INCONCLUSIVE: the interval contains 50%.
  * CONTAMINATION: games excluded per the standing exclusions (wall-jump
    artefacts, `move_cap_unadjudicated`) are counted separately; if more than
    2 of 40 games are contaminated the run is void and re-dispatched once.
- Stopping/expansion:
  * After the quick run: a SIGNIFICANT result in either direction triggers ONE
    expansion to the `screen` profile (100-opening paired tournament) to
    confirm the direction. The registered 60-opening x 17-paired-rep rating
    campaign is dispatched only on a confirmed significant signal and is
    subject to owner approval (compute cost).
  * INCONCLUSIVE -> ONE expansion to the `screen` profile; if still
    inconclusive, STOP and report inconclusive with both sample sizes. No
    rating-campaign dispatch.
  * The quick profile's registered caveat stands: a 40-game fixed-movetime
    screen swings by tens of points between runs of an unchanged engine; it
    detects gross effects only.
- No Elo claim from this screening in either direction without a significant
  result at the expanded sample. Node counts and tactical fixtures never count
  as strength evidence (the replay fixes remain correctness evidence only).
- The default term policy is NOT changed by this screening without owner
  approval; the evidence and a recommendation are reported either way.

Harness sync landed before this dispatch (same commits as the screening
prereq): `scripts/module_spec.py::effective_module_terms` now mirrors
`DEFAULT_MODULES` (empty spec selects `king_attack`, not "nothing"), the
same-commit guard compares `effective_configuration` on both axes, and the
pinned-baseline guard tests the raw spec. Regression tests updated to the
shipped default (the previous pins encoded "king_attack is off by default").

### §9.1 Quick-screen result (registered criterion applied)

Run: relative-benchmark marker revision 8, seed 20261207, quick profile (20 paired
openings = 40 UCI games, fixed movetime 300 ms/move, balanced colors), dispatch
`72d48ecd2da0`, classification `POSITIVE_RELATIVE_SIGNAL_SCREENING_ONLY`, valid
`True`, same binary both arms (sha256 `2e80256c7848`), candidate ablation mask
`king_attack`, baseline default, 20 opening clusters, elapsed 577.1 s.

| arm | W/D/L | score |
|---|---|---|
| candidate (FLAWLESS_ABLATE=king_attack, term OFF) | 25/5/10 | 68.8% |
| baseline (shipped default, term ON) | 10/5/25 | 31.25% |

Registered criterion: Wilson 95% CI of the term-ON score (= (100 − S)%).
Term-ON score = 12.5/40 = 31.25%; Wilson 95% CI = **[19.1%, 46.7%]** — **excludes
50% ⇒ SIGNIFICANT** at the registered quick-screen criterion, directionally
NEGATIVE for the term (the term-OFF candidate won the screen). The quick-profile
caveat stands: on an identical earlier binary this profile has ranged 38.8%–67.5%
across runs, so this is screening evidence, not a strength or Elo claim.

Context: consistent in direction with the 2026-12-06 term-isolation A/B blocks
(term-ON pooled 39.7% over 68 games, statistically inconclusive there).

Decision rule (preregistered above, applied verbatim): significant ⇒ ONE
screen-profile (100 paired openings = 200 games) confirmation run — dispatched
as marker revision 9 (seed 20261208, same arms). The registered 60-opening ×
17-paired-rep rating campaign happens ONLY on a confirmed signal AND owner
approval. **The shipped default term policy remains unchanged; any default
change is an owner decision, recommended after (and only after) the
confirmation run.**

### §9.2 Screen-profile confirmation result (registered criterion applied)

Run: relative-benchmark marker revision 9, seed 20261208, screen profile (100
paired openings = 200 UCI games, fixed movetime 300 ms/move, balanced colors),
dispatch `7a9b8b4cc87e`, classification `POSITIVE_RELATIVE_SIGNAL_SCREENING_ONLY`,
valid `True`, same binary both arms (sha256 `483c0dfc31fe`), candidate ablation
mask `king_attack`, baseline default, 100 opening clusters, elapsed 2750.2 s,
0 contaminated games.

| arm | W/D/L | score |
|---|---|---|
| candidate (FLAWLESS_ABLATE=king_attack, term OFF) | 97/52/51 | 61.5% |
| baseline (shipped default, term ON) | 51/52/97 | 38.5% |

Registered criterion: term-ON score = 77/200 = 38.5%; Wilson 95% CI =
**[32.0%, 45.4%]** — excludes 50% ⇒ **CONFIRMED** (the quick screen's significant
result repeats at the registered expanded n, same direction). The harness's
opening-clustered model gives the term-OFF candidate +38.4 to +125.0 relative
Elo — reported as the harness's screening output, NOT as an Elo claim: the
rating-grade estimate is the registered 60-opening × 17-paired-rep campaign,
which runs only on owner approval.

**Recommendation for the owner (decision required, not taken):** the evidence
(quick screen 31.25% [19.1, 46.7] + confirmation 38.5% [32.0, 45.4], pooled
direction consistent with the earlier 68-game A/B at 39.7%) says the
`king_attack` eval term as currently tuned hurts strength at the tested time
controls. Options: (a) default the term OFF (`DEFAULT_MODULES = 0` /
`FLAWLESS_ABLATE=king_attack`, one line, byte-identical to ENGINE-8
`cb367fdefc74746e`); (b) re-tune the term and re-register a new A/B; (c) keep
the default unchanged and run the registered rating campaign first. Per the
mandate the shipped default is NOT changed here; the 60×17 campaign is NOT
dispatched without owner approval.

### §9.3 Known flake (recorded for the evidence ledger)

`tests/movetime_smoke.rs::ponderhit_starts_the_clock_slice_at_the_hit` flaked
twice on 2026-12-07 in CI (runs on `807174e` and `7a9b8b4`, both times on an
unchanged binary that passes elsewhere): the post-hit answer raced the
growth-prediction stop under the test's 150 ms floor. The floor is calibrated
to 50 ms (the pre-F-24 bug signature is "a few ms"; the discrimination is
preserved) in this change; if it still fails at 50 ms the mechanism is a
pending result at the hit, which would be an engine-side ponder-phase question
and is documented here as the next thing to check.

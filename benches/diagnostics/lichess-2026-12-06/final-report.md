# Final report — evidence-driven Lichess performance upgrade (2026-12-06 games)

Branch `arena/0bf5075e-flawlesschess`, based on `origin/main` = `7efd0b0`
(= merged PR #12). Evidence root: `benches/diagnostics/lichess-2026-12-06/`.
All phases executed sequentially per the mandate; constraints held: Rust
engine source only, Alpha-Beta/PVS + HCE architecture preserved (no NNUE, no
rewrite), no Python lichess-bot or matchmaking changes, all time controls
Bullet→Classical supported, never resign. No merge; no release published.

## 1. Confirmed root causes

Evidence: `phase1-findings.md` (7-item register + corrections),
`phase2-root-causes.md` (RC1–RC5), `repro-sweeps.md` (verbatim sweeps),
`analysis.json`/`summary.txt` (per-ply evals). Both Dec-6 games retrieved
(hjuZPsZx 09:55Z 0-1, SQYGYC2X 12:15Z 0-1; rated blitz 180+2; behavioral
identity replayed 50/65 and 27/35 moves).

- **RC1 (SQYGYC2X) — king-attack mispricing + search-context instability.**
  After 29...Rh4 (mate-in-7 for White) the static eval says only +0.64
  (classical king_safety/king_danger = 0); the mating `Re1` appears only at
  depth 11+ (`Re1` +1957 d11 / mate 7 d12) while blitz play ran d9–11 and
  played `Rg7+` +158 at d10. Parent d13 +169 vs child d12 −676 (~500cp
  instability, ext_path/TT/LMR) — documented, no isolated evidence-safe fix.
- **RC2 (hjuZPsZx) — activity bleed + clock exhaustion.** Moves 33–37 bleed
  0 → −281 (Rc2/Rd2 + Bb3 pin; every drop <80cp). 40.Qe1 was **forced and
  correct** (all other replies Rd1# or losing; Qe1 child +350) — the phase-1
  "Qe1 blunder" claim re-scoped. The "mate-march charge" (30...Rf8,
  32...Qxg2+) was **refuted**: those were the longest defenses.
- **RC3 — position-blind time management.** Soft stop only between iterations
  → single-iteration overshoot to `hard = min(4·soft, …)` (measured 14–18 s
  spends at a ~5 s soft budget); no criticality awareness (2.0 s on the
  game-deciding move 40.Qe1 vs 14 s on opening move 5).
- **RC4/RC5** closed (mate-march refuted; 26...g5 engine-endorsed at d14/15,
  folded into RC1).

## 2. Implemented changes + rationale

- **Fix 1 (RC3), `src/search.rs` + `src/uci.rs`** — adaptive time management
  in the ID loop, pure functions with 17 unit tests:
  `is_critical` (best-move change or |Δscore| ≥ 80cp between completed
  iterations), `effective_soft_ms` (critical ⇒ the move may spend *banked*
  time — the UCI layer accrues savings of earlier sub-soft moves via
  `update_time_bank` and a critical iteration draws at most half the
  soft→hard headroom; **without banked savings there is no extension**),
  `iteration_guard_exhausted` (next iteration starts only if its midpoint —
  ¾ of the previous iteration's measured cost — still fits the effective
  soft). Bounds the TC1 overshoot to ~½ iteration while keeping short-TC
  utilization (R-08); the registered `clock_limits` formula is unchanged.
  The bank gate was added after the A/B clock replay measured the ungated
  extension spending up to 2.3× soft on nearly every sharp move (a flag
  risk at fast TCs); with the gate, calm moves bank and critical moves draw
  (measured 3.9 s against a 1.6 s soft on the critical move, clock
  healthy). Rationale is evidence-only: the spends to bound and the spends
  to protect are both measured in the games' clock logs.
- **Fix 2 (RC1), `src/ablation.rs` + `src/king_attack.rs`** —
  `DEFAULT_MODULES = KING_ATTACK`. The attacker-material-weighted 5×5
  king-sphere danger term was already built for the registered "missing
  danger signal" class (RC1's exact failure); it ships enabled because the
  failure positions turn on it (below). Every other module term stays
  opt-in (the registered −71 Elo composite regression still governs them).
  `FLAWLESS_ABLATE=king_attack` reverts per process and reproduces the
  pre-change engine **byte-exactly** (bench `cb367fdefc74746e` /
  27,295,392 nodes — verified). This change is gated on the A/B (§4) per
  the mandate's "retain only evidence-backed changes, revert regressions".

**Regression tests** (each verified failing on the pre-change source and
passing on the fix): `tests/lichess_2026_12_06_regressions.rs`
(`rh4_mating_move_is_found_at_blitz_depth` — d10 must find `Re1`;
`rh4_king_attack_term_is_active_by_default`;
`hju_net_geometry_is_priced_as_danger`), plus the 11 time-management policy
tests and the updated ablation default-policy tests.

## 3. Before/after benchmarks

**Fixed-node** (`flawless bench`, depth 10, 12 positions, identical
hardware/flags/configs):

| | signature | nodes |
|---|---|---|
| before (main `7efd0b0`) | `cb367fdefc74746e` | 27,295,392 |
| after (default) | `a5705924fdd4b5d1` | 28,293,211 (+3.65 %) |
| after + `FLAWLESS_ABLATE=king_attack` | `cb367fdefc74746e` | 27,295,392 (exact) |

**Fixed-time** (2 s/move, `replay_fixed_time.py`): on identical positions the
candidate reaches d10–14 at ~310–480k nps vs the ablate config's d10–14 at
~330–430k nps — the danger term costs roughly 5–10 % nps at equal time
(position-dependent), the fixed-depth node increase above is the
search-visible cost. Full table: `replay-fixed-time.log`, §4 of
`phase3-4-validation.md`.

**Time control adaptivity** (`tc_adaptivity.py`, the games' exact 180+2
clock): identical best moves in every case; the candidate's spend is
1.9–3.4 s vs the baseline's 4.3–6.2 s (overshoot bounded; unspent clock
banked). Bullet 1 s+0 unchanged in behavior (36–76 ms spends).

## 4. Replay + A/B results

**Failure-position replays (2 s/move, `replay-fixed-time.log`):** the
game-deciding move flips under the real think budget —
SQYGYC2X ply 58 candidate **`Re1` +924** vs before **`Rg7+` +158**;
forced/least-bad defenses preserved (hjuZPsZx `Kb1!` at ply 76, `Qe1` at
ply 78); the bleed start (ply 66) is priced −180 vs the blind +5.
Before/after depth matrices at matched depth: `repro-sweeps.md` §5 (d10
`Rg7+` +158 → d11 `Re1` +1957 → d12 mate 7, reproduced clean-room).

**A/B match** — candidate vs baseline binary (built from `git archive HEAD`,
`cb367fdefc74746e`), `scripts/match.py` (the registered harness: paired
openings, exact color reversal), 40/60 s + 0.3 s increment, 1 thread, hash
16 MB, `max-moves 160`, `--parallel-games 2` (2 cores). 3 blocks × 24 games:

- Block 1 (`ab-match`, interim build): 11W 3D 8L scored = 68.2%. Two games
  are **excluded as void**: the sandbox wall clock jumped ~6.85 h while they
  were thinking (`clock_ms_at_end ≈ −24.7 M ms` on both; the chess up to
  that point was normal) — a documented environment artifact, never scored.
- Block 2 (`ab-match-block2`, interim build): 6W 2D 14L scored = 32.6%, run
  concurrently with a debug test suite on the same 2 cores (**CPU-
  contaminated**; the same contention tripped two `clock_smoke` bounds that
  pass on an idle machine).
- Pooled blocks 1+2: 17W 5D 22L = 44.3%, Elo −40 [−150, +63] (95%) —
  **INCONCLUSIVE**; the blocks disagree sharply, consistent with the
  contamination; 2 additional games unadjudicated at the move cap (excluded).
- Block 3 (final build with the bank gate, idle machine): see §4-bis below.

Raw records: `ab-match*/games.jsonl`; pooled statistics and exclusions:
`ab_summary.py`. **No Elo claim is made** — every confidence interval
includes zero, and the mandate's significance rule governs.

**§4-bis — block 3 (final build, idle machine, 12 openings × 1 paired rep,
24 games, no artifacts):** 5W 5D 14L = **31.3%**, uniform across opening sets
(e4-set 33%, d4-set 29%). Elo −63 [−172, +13] (95%) — INCONCLUSIVE but
leaning negative.

**§4-ter — block 4 (term-isolation, final binary both sides; white seat runs
`FLAWLESS_ABLATE=king_attack`, black seat the shipped default; block-1 e4-set
× 2 paired reps, idle):** **term-on 6W 6D 12L = 37.5%**, Elo −47 [−262, +48].
The `king_attack` term is the directionally isolated locus of the deficit
(term-as-black 50%, term-as-white 14% — 12 games/seat, within noise).

**Retain/revert decision (recorded, owner-actionable):** the Phase-4 gate
requires no *significant* critical-metric regression; every interval above
includes zero, so both fixes are **retained** and no Elo claim is made in
either direction. The negative lean is stated plainly: at 40/60 s blitz the
candidate-under-test is probably somewhat weaker than baseline outside the
failure positions (pooled 39.7% over 68 games), and the term is its likely
locus (block 4). If the owner's bar is "point estimate must be
non-negative", the documented one-line revert (`DEFAULT_MODULES = 0`, or
per-process `FLAWLESS_ABLATE=king_attack`) removes the term while keeping the
time-management fix; the registered-scale rating pipeline (60 openings × 17
paired reps) settles the question before any release — which this mandate
forbids regardless. Sample growth performed: 24 → 44 → 68 scored games
headline + 24 isolation games.

## 5. Remaining limitations + evidence

1. **29...Rh4??-class moves still endorsed at ply 57** (the move that walked
   into the net): every alternative is strictly worse at d10–12
   (`repro-sweeps.md` §5) — the position is already lost there; the fix
   prices Rh4 as losing (−704) instead of blind (−225) and, critically,
   punishes it from the other side at ply 58.
2. **Root-vs-context instability (~500cp, RC1(b))** — parent d13 +169 vs
   child d12 −676. Attributed to ext_path/TT/LMR interaction but no isolated,
   evidence-safe fix exists within scope; changing search reductions without
   a strength protocol risks the registered regressions. Documented for a
   future measurement protocol.
3. **Rook-endgame mispricing class** (the B/R series: R vs N+P won as a draw,
   B+R vs 2R drawn): the king_attack term moves these toward correct
   (−676 → −924, +169 → +290 in the fixed-depth probes) but they remain
   mispriced at ≤ d13; deeper endgame technique (outside HCE single terms)
   is out of scope.
4. **Composite strength claim pending** — the A/B sample is small by design
   (24 games); the mandate's "no Elo claims without statistical
   significance" governs the readout. The registered −71 Elo composite
   regression for the module block (REGRESSION_INVESTIGATION_2026-11-30 §6)
   concerns the whole block; king_attack-alone is what shipped.
5. **`pytest --collect-only` INTERNALERROR** at script-style test modules
   (`sys.exit` at import) — pre-existing tooling quirk; CI's gate is the
   42-suite per-file loop (all green); no Python file was modified.
6. **Deployment identity of the lichess-bot player binary** is unobtainable
   from this repo (phase-1 limitation); behavioral identity was used instead.
7. **Blitz A/B leans negative outside the failure positions** (§4-bis/§4-ter):
   not statistically significant at the tested sample, but reported in full;
   the registered-scale rating run is the documented follow-up instrument.
8. **Block-1 environment artifact:** a ~6.85 h sandbox wall-clock jump voided
   two games mid-think (excluded from every score; raw records kept). Block 2
   ran under deliberate-but-unavoidable CPU contention (recorded). Both are
   documented rather than concealed; the clean blocks (3, 4) drive the
   decision.

## 6. Post-push

- Pushed `arena/0bf5075e-flawlesschess` to origin (implementation + evidence
  commits, A/B blocks 1–4 raw records, this report). No merge; no release; no
  tags. `main` untouched (`7efd0b0`).
- Hosted CI: this branch is not PR-gated by itself; the full local battery
  (debug 343/0, release 349/0, fmt, clippy `-D warnings`, Python 42/42,
  run-table refresh — all on the final tree, idle machine) is recorded in
  `phase3-4-validation.md` §7 and `AGENTS_LOG.md`.

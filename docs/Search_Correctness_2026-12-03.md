# Search Correctness and the Exact KPK Solver — 2026-12-03

Milestone document for the stacked PR on top of `ced0fc2` (parent branch
`arena/3661c211-flawlesschess`). Scope: two verified search defects with
regression tests, the TT extension-budget investigation, and a bounded, fully
validated KPK endgame solver with a safe evaluation overlay.

## 1. Quiet-mate detection in queen-flight quiescence

**Defect (confirmed).** A quiet checkmate reachable at quiescence depth was
replaced by the stand-pat value of the *queen-flight* search extension: the
queen-flight gate concluded "no queen flight prevents this" and returned a
stand-in score (`~1459`, queen material territory) instead of the mate value
(`29999`). The tactical pattern: a queen-delivered mate where the defender has
no flight squares, in a position where the queen is (or becomes) attacked.

**Reproducer.** `6k1/Q7/8/1n6/2R5/8/8/6K1 w - - 0 1` (and the colour mirror
`6k1/8/8/2r5/1N6/8/q7/6K1 b - - 0 1`; boundary control
`6k1/Q7/8/8/2R5/8/8/6K1 w - - 0 1` without the knight). The defect is a
*quiescence-level* value: at root level PVS finds the mate through the move
loop regardless, so no UCI-level reproducer exists (`info depth … score mate`
was always correct). The value leak was isolated with a temporary probe
(`probe_tmp`) and is covered by regression tests at the level where it lives.

**Fix.** The quiet-mate gate is now bounded to the queen layers: a quiet move
that delivers checkmate keeps the mate value; the flight-based stand-in only
applies while the queen is actually on the board and under attack. Bounded to
the queen layers to avoid uncontrolled search expansion.

**Tests** (`progress_tests` in `src/search.rs`):
`quiet_mate_is_kept_by_queen_flight_quiescence`,
`quiet_mate_gate_is_bounded_to_the_queen_layers`,
`quiet_mate_gate_is_colour_symmetric`.

**Impact.** Bench signature `cb367fdefc74746e` preserved (best moves in the
fixed bench suite unchanged); node count 35,098,299 → 35,101,104 (+0.008%).

## 2. TT cutoffs and the check-extension budget

**Investigation.** A transposition entry stores a bound produced under a
specific remaining check-extension budget (`EXT_BUDGET = 3`, tracked per line
in `ext_path`). The same position (same `Position::hash`, same halfmove clock)
is reached with different spent-extension counts in different lines, so a
stored bound could be reused under a *different extension policy*.

**Evidence.**

* TT-on vs TT-off best-move equality is *not* evidence here: the search is
  deterministic, so a wrong-but-consistent value cannot be exposed that way.
* An instrumentation pass found ambiguous-context hits (same node, different
  remaining budget) in 6 of 120 random positions at depth 6.
* A controlled experiment (`search_with_ext`, since replaced by unit tests)
  proved policy-inconsistent values on one subtree: depth-5 value 670 with the
  budget exhausted vs 677 with a fresh budget (and −54 vs −52 from the other
  side of the window) for the same position.

**Defect confirmed.** Reusing the bound across extension-budget contexts is a
correctness problem: the cutoff returns a value computed under a search policy
the current node does not follow.

**Fix (mathematically justified, measured).** The TT key becomes contextual:
`contextual_key(key, halfmove, ext_remaining)` mixes the halfmove clock and the
remaining extension budget (`(EXT_BUDGET - ext_used).clamp(0, 3)`) into the
16-bit key and the index. Entries are therefore only reused in the context
they were produced in. `extract_pv` probes the move at budgets 3→2→1→0.

**Cost/benefit.** Bench signature preserved (`cb367fdefc74746e`); node count
35,101,104 → 35,313,908 (+0.61%); depth-6 corpus 330.9M → 239.6M nodes (27.6%
*less* work — ambiguous re-entry previously re-searched subtrees that the
contextual key now lets the engine reuse consistently). Score comparison
(base vs fixed) over 120 random positions: 2 differences at depth 5, both
base-only policy artifacts.

**Test.** `tt::tests::extension_budget_context_separates_entries` (an entry
stored at one budget must miss at another, and at another halfmove clock).

## 3. Exact KPK solver (`src/kpk.rs`)

**What it is.** A complete retrograde solver over every legal KPK state:
White king, White pawn, Black king — or the same with colours swapped
(vertical flip). Table `64 × 64 × 24 × 2 = 196,608` canonical states
(pawn files `a`–`d` after the file mirror), 165,676 legal. The solver carries
its own geometry and move generation (no `crate::attack` / `crate::movegen`
calls), so a defect in one cannot silently validate the same defect in the
other; the test suite compares the two exhaustively.

**Exact semantics.**

* `Win` = the pawn side promotes by force against best defence, **ignoring the
  fifty-move and repetition rules**. `plies` is the distance to promotion
  counting the promoting move. The pawn side can never lose in KPK.
* `Draw` = best defence holds: stalemate of either side, KxP into K versus K,
  or a promotion that does not win.
* `Unsupported` = anything else (wrong material, illegal position). Callers
  fall back to their own evaluation.
* **Not modelled:** the fifty-move rule and repetition (see the module docs
  for why the search overlay is still rule-safe).

**Promotion rule (the subtle part).** A promotion wins for the pawn side
unless *every promotion piece* is saved by the defender:

1. the defender recaptures the fresh piece at once (the promotion square is
   adjacent to the defender king and not defended by the pawn-side king) —
   K versus K, a draw; or
2. the position right after the promotion is stalemate. The pawn side then
   promotes to a rook instead (the rook attacks less, so it usually still
   wins), so the move only draws when the queen *and* rook promotions both
   stalemate. In the whole legal domain this happens on exactly 4 squares
   (`b8`/`g8`/`b1`/`g1` with the defender king in the far corner).

The geometric recapture rule (`adjacent(bk, promo) && !adjacent(wk, promo)`)
was cross-checked against python-chess capture legality on all 104,672
promotion edges: 0 disagreements. No promotion in the domain relies on a
knight/bishop underpromotion win (verified), so the queen/rook rule is exact.

**Bugs found and fixed during validation.**

1. The defender's capture-the-pawn draw leaf was emitted whenever the defender
   king was adjacent to the pawn, ignoring whether the pawn-side king defended
   the pawn. Classic tablebase bug: every escorted pawn looked drawn. Three
   regression fixtures (`defended_pawn_cannot_be_captured`).
2. "Promotion is always an immediate win" was false — see the rule above.
   Fixtures: `poisoned_promotion_is_a_draw`,
   `double_stalemate_promotion_square_needs_the_king`,
   `defender_steps_into_the_recapture` (side to move decides).

**Exhaustive validation** (`scripts/kpk_verify.py`, independent
python-chess-driven retrograde; run `cargo run --release --example kpk_dump >
table.txt && python3 scripts/kpk_verify.py < table.txt`):

| check | result |
| --- | --- |
| dump enumeration vs independent python-chess legality | 662,704 states, 0 missing, 0 spurious |
| win/draw verdicts | 662,704 compared, **0 mismatches** |
| ply distances (independent depth-bounded computation) | **0 mismatches** |
| geometric promotion rule vs python-chess legality | 0 disagreements |
| underpromotion-dependent wins | 0 (queen/rook rule exact) |

Terminal statistics over the promotion edges: 104,672 Q/R edges (3,008
recapturable, 101,664 safe), 296 mate-by-promotion, 48 stalemate-by-promotion
edges (36 queen stalemating squares, of which 4 draw under every piece), 105,000
N/B edges (insufficient material). Win states: 445,128 of 662,704.

**Search integration.** `kpk::search_score` overlays the exact verdict in the
evaluation (the tuner's `breakdown` stays pure HCE):

* rule-based draws are decided in `search()` *before* the evaluator runs
  (insufficient material, repetition, fifty-move/claimable draw) and are never
  overridden;
* a theoretical win of two plies or more is only used while the forced
  promotion arrives before the fifty-move clock can reach 100
  (`plies > 1 && halfmove + plies > 99` drops it) — beyond that the ordinary
  evaluation decides, and a theoretical win can never turn a claimable draw
  into a win; a win realized on the very next ply applies at any counter,
  since making the move ends the game before a claim could matter;
* draw verdicts are exact at any clock and always reported;
* a win scores `WIN_OVERLAY_BASE − (plies − 1)` centipawns (base 500), graded
  by distance to promotion so faster wins are preferred. The base sits
  strictly below the material value of the realized promotion: the verified
  promotion plan must always outrank the score of delaying it, so the search
  promotes the pawn instead of shuffling the winning king. (Review found the
  original scale — just below `MATE_BOUND` — failed exactly this property at
  depth 1; the promotion-preferring behavior is a tested regression now.)
* no move legality is affected — the legal move set keeps coming from the
  engine's move generator.

**Tests.** 21 unit tests in `src/kpk.rs` (semantic regressions with
hand-verified lines, symmetries, geometry, overlay contract) plus
`successors_match_engine_movegen_on_every_legal_state`: the solver's successor
lists agree move-for-move with `crate::movegen` on every one of the 662,704
legal states.

## 4. Evaluation impact

The KPK overlay changes evaluation only for exact KPK positions (both
`evaluate` views; `breakdown`/`term_vector`, the Texel pipeline, stay pure
HCE). Default evaluation weights are unchanged; no tuning campaign ran in this
milestone. The symbolic modules remain default OFF.

## 5. Bench identity

The legacy bench signature mechanism is untouched (historical meaning
preserved). The extended evidence fingerprint (binary SHA-256, source commit,
node count, benchmark configuration, toolchain/platform) is recorded in the
per-comparison manifests under `benches/evidence/` (see the PR description).

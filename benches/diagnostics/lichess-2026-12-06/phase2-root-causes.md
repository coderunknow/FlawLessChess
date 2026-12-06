# Phase-2 root causes — FlawLessEngine Lichess 2026-12-06 failures

All reproductions use fresh single-PV engine processes (clean room, no TT carryover)
unless noted. Positions are from `analysis.json` (FENs reconstructable via
`probe_alternatives.py`). Scores are side-to-move POV; "White +X" means the mover's
advantage. Depth-matched comparisons are labeled with the exact depths.

## RC1 — SQYGYC2X collapse: shallow-depth king-attack mispricing + search-context instability

**Problem.** After Black's26...g5 (engine-endorsed at d14/d15: `g7g5`, −82/−123), White's
**29.Qh3!** swings the evaluation −114 → −679 on the opponent's move. Black's reply
29...Rh4 (the game move) is objectively losing to **30.Re1!!** with a forced mate — but
the engine at blitz depth treats it as playable.

**Reproduction (fresh engine, exact outputs recorded in `probe-alternatives.log` and the
2026-12-06 session transcript):**

| position | depth | result |
|---|---|---|
| after 29.Qh3 (Black to move) | d10 | best `Rh4` −145 |
| after 29.Qh3 | d11 | best `Rh4` −225 |
| after 29.Qh3 | d12 | best `Qxf7` −676 (Rh4 now worse) |
| after 29...Rh4 (White to move) | d10 | best `Rg7+` **+158** (looks fine for Black) |
| after 29...Rh4 | d11 | best `Re1!` **+1957** |
| after 29...Rh4 | d12 | best `Re1` **mate 7** (`f1e1 f5f8 c7g7 g8h8 e1e7 d5g2 h3g2 …`) |
| before 29.Qh3 (White to move) | d13 | best `Qh3` **+169** (PV follows `Rh4`) |

Two defects are measurable:

1. **Shallow-depth king-attack mispricing (eval/d10 horizon):** the position after
   29...Rh4 is a forced mate for White (M7 at d12) yet evaluates at only **+158 at d10**
   — the depth at which a 180+2 blitz move typically searches (3–7s). The HCE does not
   price the h-file battery + back-rank net (Rc7/Rh3 vs h7/g8 with Re1 arriving) until
   two plies deeper. The engine therefore plays26...g5 (endorsed) and29...Rh4 among its
   "least-bad" moves at shallow depth.
2. **Search-context instability (~500 cp):** the parent search at d13 backs up only
   **+169** through 29.Qh3 while the identical subtree searched from the child root at
   d12 scores **+676** (and the Rh4 branch itself flips from +158 at d10 to M7 at d12).
   Equal remaining depth, different contexts (root vs interior; extension-budget context
   `ext_path`, TT contextual keys, LMR state) — the interior search loses the attacking
   line.

**Root cause.** (a) King-safety evaluation underestimates exposed-king mating nets at
shallow depth (the −565 swing lands only when the opponent's move arrives); (b) the
search backs up attack lines ~500 cp weaker from interior contexts than from roots.
At blitz time controls the engine never reaches the d11+ evidence.

**Proposed fix.** (1) Time-management fix RC3 so critical positions reach decisive
depth. (2) Evidence-backed king-attack evaluation improvement: score the specific,
identified geometry (h-file/7th-rank battery against an uncastled/pawn-stormed king) so
the d10 mispricing shrinks; must be justified by the position set above and measured by
Phase-4 replays + A/B, reverting if it does not move the failure positions. (3) Defer
search-structure changes (extensions/LMR) until (1)+(2) are measured — the instability
reproduction stays as the regression probe.

## RC2 — hjuZPsZx collapse: unrecognized activity bleed + clock exhaustion

**Problem.** Equal game (eval ±50) through move 33; Black's rook invasion
(33...Rxe5 34.Qxe5 Bb3 35.Rd3 Re8 36.Qg3 Re2 37.Rd4 Qf5 38.Re4 Rc2+ 39.Kb1 Rd2) walks
the eval 0 → −79 → −281 with **no single drop ≥ 80 cp** — the engine never flags the
accumulating danger. Then the Rc2+/Rd2 net threatens Rd1#; 40.Qe1 is the only move and
loses the queen (verified below).

**Reproduction (fresh engine per reply, d11, from the position after 39...Rd2):**
every White reply except queen moves along the g3 diagonal and Qg5 is **mate-in-1**
(`Rd1#`); `Qe1` is the unique move avoiding mate (child score +350 for Black =
queen-for-rook). The engine played it correctly. The deep-dive PV at d15
(`g3e1 d2d6 b1a1 d6d1 e1d1 b3d1`) contains the deflection — the tactic was seen;
the loss was forced by the earlier bleed.

**Root cause.** (a) The evaluation/search has no danger recognition for slow activity
bleeds (pinned/overloaded pieces: Rd4 on the d-file with Bc7 battery, king on b1
against Rc2/Rd2 + Bb3); each individual move looks quiet. (b) Clock exhaustion made the
end phase unrecoverable: 53s were spent on four stable opening moves (Bf4 14s at eval
+16; a3 11s; Rxd5 14s; Ng3 14s) leaving 0:37 at move 40 (~2s/move under the fixed
`mtg=40` plan).

**Proposed fix.** RC3 (adaptive time management) addresses (b) directly. For (a),
the identified geometry (rook on 7th/2nd + back-rank king + overloaded defenders) is
folded into the same eval evidence set as RC1(2); if Phase-4 replays show no movement,
record as remaining limitation (no speculative heuristics).

## RC3 — Time management: iteration overshoot + no criticality adaptivity

**Problem.** (TC1) `clock_limits` (`src/uci.rs:1069`) plans `soft ≈ 5.3s` at 180+2 early,
but `soft_ms_reached` is checked **only between iterations** (`src/search.rs:724`) and a
running iteration may overshoot to `hard = min(4·soft, …) ≈ 20s`: observed 14s/14s/14s/
18s spends on stable opening moves. (TC2) The per-move budget is position-blind: the
game-deciding move 40.Qe1 received 2.0s (clock forced) while opening move 5 received
14s; nothing reallocates time toward critical positions.

**Reproduction.** Clock tables in `summary.txt` (per-move `spent_s` from the PGN %clk
annotations), engine `clock_limits` unit tests for the formula side. The R-08 comment
records that the former predictive iteration stop was removed because it underspent at
10s time controls (116/234 ms used) — any fix must keep short-TC utilization.

**Root cause.** Budget policy = fixed formula (mtg default 40) + between-iterations
soft stop; no iteration-start guard, no position-criticality signal.

**Proposed fix.** (1) Iteration-start guard: skip starting iteration d when
`elapsed + est(d) > soft`, where `est(d)` grows from the previous iteration's measured
time (kept conservative at short budgets so 10s-TC utilization is preserved — the R-08
requirement). (2) Criticality-adaptive soft: extend the budget (up to `hard`) when the
last iterations show score instability (|Δscore| above threshold) or a best-move change;
shrink it in stable positions. Both are measured in Phase 4's time-control matrix
(Bullet→Classical ±increment) and reverted if the matrix or A/B matches regress.

## RC4 — "Mate-march" claim: REFUTED (no fix)

The earlier reading that30...Rf8 (SQYGYC2X ply 60) and32...Qxg2+ (ply 64) were reckless
is wrong. Fresh-engine per-reply sweeps (movetime 3000, each reply its own process):

- before 30...Rf8: essentially all Black moves lead to mate-in-2..4; **Rf8 leaves
  White +1974 with no forced mate found at d10** (longest resistance), Qe5 +1689.
  Rf8 is the best defensive try (the game's mate followed anyway).
- before 32...Qxg2+: most moves are mate-in-1..3; **Qxg2+ delays to mate-in-4** — the
  longest resistance again.

Playing to the end in lost positions is the mandate's required behavior; the move choice
was correct. Recorded to close the claim.

## RC5 — 26...g5 loosening (secondary, folded into RC1)

The engine's own deep choice (d14/15 `g7g5` −82/−123) in a slightly-worse position; it
enables the later h-file attack but is defensible at its depth. No separate fix; the
king-attack pricing of RC1(2) is the evidence-backed lever, measured on the same set.

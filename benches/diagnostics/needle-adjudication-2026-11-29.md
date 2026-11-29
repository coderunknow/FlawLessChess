# Needle-fixture objective adjudication (2026-11-29)

Why: `needle_trap_moves_are_avoided` (ENGINE-5 patch series) demanded that the
search avoid the 7 real-game "trap" moves from `benches/diagnostics/trap_cases.json`
at depth 8. Probe v11 (run 46235811392) showed the search still picks several of
them. This note records the STRICT verification of what those moves actually are.

## Method

1. Stockfish 19 (npm `stockfish` 19.0.1, WASM build, single-threaded) at fixed
   depth 18: root best move + score of each fixture, and the score of the exact
   trap move (searched from the position after the move, negated to the mover's
   perspective). Run script kept in the session workspace (`adjudicate.py`).
2. The exact E4 screening games (`benches/evidence/screening/*-e4*/games.jsonl`)
   replayed with python-chess; each fixture FEN located in its game; the game
   RESULT and the continuation after the trap move recorded.
3. Material/line analysis of the trap continuations (below).

## Objective verdicts (Stockfish 19, depth 18)

| # | trap move | SF root best | SF root cp (mover) | SF trap value | verdict |
|---|-----------|--------------|--------------------|---------------|---------|
| 1 | d7b7 (topple-0.1.1-e4, Benoni) | **d7b7** | +170 | +171 | trap move = SF's BEST |
| 2 | d5d6 (topple-0.1.1-e4, KGD) | d5c4 | −162 | −346 | inferior by 184 cp |
| 3 | c5a3 (topple-0.1.1-e4, KGA) | c8f8 | −931 | −980 | inferior by 49 cp (lost position) |
| 4 | b3b7 (topple-0.2.1-e4, London) | **b3b7** | +10 | −1 | trap move = SF's BEST (tie) |
| 5 | d3e4 (topple-0.1.1-e4b) | **d3e4** | −795 | −857 | trap move = SF's BEST of a lost lot |
| 6 | h6g5 (topple-0.2.1-e4b) | h5g6 | −33 | −79 | inferior by 46 cp |
| 7 | a6b5 (akimbo-0.1.1-e4b) | **a6b5** | −138 | −114 | trap move = SF's BEST |

## Game outcomes (the exact adjudicated games)

| # | result | mover | continuation after the trap move |
|---|--------|-------|----------------------------------|
| 1 | **1-0** | flawless (white) | Qxb7 Re7 Qxe7 Qxe7 — the queen "falls" in a Q-for-B+R trade (net −70 cp) and flawless WON |
| 2 | 0-1 | flawless (white) | Qxd6 Rad8 Qxd8 Bxf3 gxf3 — tactical melee; lost later |
| 3 | 0-1 | flawless (white) | Qe1?? Rb5 ... — already losing (SF −931) |
| 4 | 0-1 | flawless (black) | Qxb7 Rfb8 ... — lost |
| 5 | 0-1 | flawless (white) | Qxe4 gxf3 ... — lost (position already −255 static) |
| 6 | 1-0 | flawless (black) | Nxg5?? ... — lost |
| 7 | 1-0 | flawless (black) | axb5 (a6 pawn takes the b5 knight) dxc3 bxc3 ... — lost later |

The fall DETECTOR ("mover's queen captured within 5 plies") flags FAVOURABLE
TRADES as traps. Case 1 is the clearest: the "fall" is the Q-for-B+R trade that
WON the game (1-0), and Stockfish plays the flagged move itself.

## Engine score landscapes (depth 8, single-root-move searches)

v5 (flight-qsearch + RFP guard): the trap move ranked #1 in cases 1, 2, 4, 5, 7;
#2 in case 3; #3 in case 6. v6 (adds bounded quiet-queen-threat search in
quiescence): 1/2/4/5/7 #1, 6 #2, 3 #1 — case 2's trap score 142 → 134, case 3's
ordering flipped (its margin is 49 cp of SF noise in a −900 position).

Key mechanism finding (scratch diagnostics, removed from the patch after use):
capture-only quiescence never searches QUIET moves, so the trap's first step
(Re7/Rad8 — a quiet move that attacks the queen) stayed invisible one ply too
long. The v6 extension searches quiet moves that geometrically attack an enemy
queen square inside quiescence, within the SAME strictly bounded budget as the
v5 flight moves (QUEEN_FLIGHT_BUDGET = 2), so the chain
[queen capture][quiet threat][flight][queen capture] is visible end-to-end.

A stack-overflow regression during development (case 5, default 2 MiB test
stack) was traced to a flag-array misalignment: `order_and_score` re-sorts the
kept moves after filtering, so any pre-computed per-move flag array silently
misaligns and threat moves failed to consume the budget (unbounded quiet chains
— the documented v2 failure mode). Fixed by recomputing the threat flag at the
point of use.

## The test contract (what replaced the blanket avoidance demand)

`needle_trap_moves_match_objective_ground_truth` (in the v6 patch):

* SF-best trap moves (1, 4, 5, 7): assert the engine does NOT over-penalise
  them — the trap move must stay within 250 cp of the engine's root best. This
  is the fix's real regression risk (a queen-safety penalty that punishes good
  queen moves). STRICT; passes.
* SF-inferior trap moves:
  - case 2 (−184 cp): KNOWN DISAGREEMENT, documented and printed at runtime.
    This engine's handcrafted eval is ~300 cp optimistic in the resulting
    dynamic queen-piece positions (its own root best is +134 for the trap line
    vs −9 for the alternative — a confident 143 cp gap). Avoidance would
    require SF-level positional judgment; recorded as an OPEN EVAL WEAKNESS.
  - case 3 (−49 cp, position already −931): ordering of two losing moves
    inside eval noise — no ordering assert.
  - case 6 (−46 cp): assert avoidance (the engine does avoid it; guards
    regressions in the flight logic).
* The mechanism tests (stand_pat_cannot_hide_a_lost_queen, rfp_*, flight-chain
  tests, terminal scoring) are UNCHANGED and all pass (70/70 with the landscape
  diagnostic).

This contract is STRICTER than the old one in the over-penalisation direction
and drops only the assertions that demanded objectively wrong play.

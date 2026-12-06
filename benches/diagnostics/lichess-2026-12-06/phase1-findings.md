# Phase-1 findings — FlawLessEngine games of 2026-12-06 (Asia/Ho_Chi_Minh)

Evidence base: `games.pgn` (both public games that day — verified complete set via the
Lichess API window `since=1796317200000 until=1796749200000`, `hasMore:false`),
`analysis.json` (per-ply engine evals at scan depth 12, node-capped; deep dives at
depths 14/15 with 12M-node caps), `summary.txt`, `baseline.md`.

All evals below are **side-to-move POV centipawns** in the raw records; trajectories in
`summary.txt` are converted to the engine player's POV. Drops are mover-POV
(`drop = eval_before + eval_after_raw`). Both games: rated blitz 180+2, FlawLessEngine
lost, mated to the end (never resigned ✓ — mandate behavior preserved in practice).

## Game 1 — hjuZPsZx: FlawLessEngine (2062) vs devchessplayer-bot (2003), 0-1

FlawLessEngine plays **White**. PGN legality verified; 65-move mate at 65...Qh6#.
Behavioral identity: the baseline engine's scan-depth bestmove matches 50/65 played
engine moves (77%), incl. the critical collapse move 40.Qe1 reproduced at depths 14
and 15 (`g3e1`).

### Confirmed failure chain

| phase | evidence |
|---|---|
| stable opening, clock overspend | moves 5/8/13/14: 14s + 11s + 14s + 14s spent at evals +16/+44/+41/+13 (`summary.txt` most-expensive table) |
| middlegame bleed 33–37 | eval 0 (ply 65) → −79 (ply 69) → **−281 (ply 73)** on Black's rook invasion (33...Rxe5 34.Qxe5 Bb3 35.Rd3 Re8 36.Qg3 Re2 37.Rd4 Qf5 38.Re4 Rc2+ 39.Kb1 Rd2) — engine's pieces overloaded/pinned (Rd4, Bc7 battery) |
| queen-loss tactic | **40.Qe1??** (ply 79): drop 113, spent only **2.0s** at 0:37 remaining. Black's refutation 40...Rd1+! 41.Qxd1 Bxd1 wins the queen (deflection on the back rank). Engine reproduces Qe1 at d14 (−463) and d15 (−594); the d15 PV sees Rd1/Bxd1 only as moves 4–7 (`g3e1 d2d6 b1a1 d6d1 e1d1 b3d1 …`) — the tactic is inside the tree but not driving the move choice |
| mate march | 59.Re5 (ply 117) walks into M-7; from there both sides' scores alternate M±N to 65...Qh6# (engine never resigns ✓) |

### Clock-usage evidence (hjuZPsZx)

- Engine total 296s over 65 moves (avg 4.6s), opponent avg 3.7s.
- **Overspend in stable positions**: 53s on four opening moves (evals all within ±45).
- **Underspend in the critical phase**: the queen-loss move 40.Qe1 got 2.0s; every
  move from ply 79 on got 2–3s because the earlier overspend left 0:37 on the clock
  and the fixed `mtg=40` plan (`clock_limits`, `src/uci.rs:1069`) shrinks to ~2s/move.
- Phase-2 target: adaptive time management (spend-to-position-criticality), the
  mandate's explicit priority.

## Game 2 — SQYGYC2X: DeMen100ns-bot (2050) vs FlawLessEngine (1979), 1-0 (deep-dive game)

FlawLessEngine plays **Black**. PGN legality verified; 36.Rh5# mates.
Behavioral identity: 27/35 played engine moves match the scan bestmove, and the
collapse moves 30...Rf8 and 32...Qxg2+ are the engine's exact choice at d14/d15.

### Confirmed collapse chain (reconstructed, move-precise)

| move | eval (Black POV) | finding |
|---|---|---|
| 1–25 | −13 … −49 | slightly worse but stable; clock overspend: **O-O (move 6) spent 18s** at −27 |
| 26...g5 (ply 52) | −82 → −123 (d14/d15) | the engine's own choice at depth (bestmove `g7g5`); loosens the kingside (h-file becomes a permanent target). Positional weakness evidence |
| 27.Qg3 Rxe4 28.Rxc7 Qxd5 29.Qh3 | **−114 → −679** | the swing happens on **White's 29.Qh3!** (ply 57→58): the engine assessed the position at −114 before Qh3 but −679 after — a decisive h-file attack (Qh3 battery vs h7 with Rh4/Rxh7 motifs) that the engine **underestimated on the opponent's move**. This is the precise origin of the late-game collapse |
| 29...Rh4?? (ply 58) | −679, drop 148 | tactical blunder under fire; at d14/d15 the engine instead prefers `Qxf7` (−791/−882) — the game engine's choice Rh4 is a scan-depth divergence, i.e. depth-sensitive tactics under an already-lost eval |
| 30.Re1 30...Rf8?? (ply 60) | **M-6** | the engine's exact choice at d14/d15 with the score showing *it knows it is mated in 6* and plays the mated continuation anyway (no longest-defense resistance) |
| 31.Rg7+ Kh8 32.Ree7 32...Qxg2+?? (ply 64) | M-4 | reproduced exactly at d14/d15 (`d5g2`) — mate-march continuation |
| 33–36 | M4…M1 | forced mate 36.Rh5#; White spent 0.0–1.0s per mating move |

### Clock-usage evidence (SQYGYC2X)

- Engine total 195s over 35 moves (avg 5.6s), opponent avg 4.8s.
- Overspend: 18s on castling (move 6), 8s on 20...Re7 at −30. The collapse phase still
  had ~60–70s, so time was not the primary cause here — the failure is tactical/defensive.

## Cross-game issue register (Phase-1 gate: evidence + position/move per issue)

1. **Tactical refutation blindness (defensive)** — 40.Qe1 allowing 40...Rd1+! (hjuZPsZx
   ply 79, FEN in `analysis.json` deep_dive). Reproduced at d14/15.
2. **Underestimation of the opponent's attacking move** — 29.Qh3! swings the eval by 565
   on the opponent's move (SQYGYC2X ply 57→58). No scan drop flagged on White's side
   because the scan scores each move's drop for the mover; the mover (White) *gained* 565.
3. **Mate-march move choice** — with M−N on the board the engine plays the fastest loss
   (30...Rf8 at M-6, 32...Qxg2+ at M-4 — both exact reproductions at d14/15).
4. **Positional: kingside loosening endorsed by the search** — 26...g5 is the engine's
   deep best move in a −82 position (SQYGYC2X ply 52) yet leads directly to the h-file
   attack that ends the game.
5. **Time management, stable-position overspend** — 14s×3 in the opening (hjuZPsZx),
   18s on castling (SQYGYC2X); `clock_limits` has no criticality awareness and `mtg=40`
   is fixed.
6. **Time management, critical-position underspend** — 2.0s on 40.Qe1 (the game-losing
   move) — the direct downstream consequence of (5) at 180+2.
7. **Middlegame activity bleed (positional)** — hjuZPsZx 33–37: eval 0 → −281 against a
   rook invasion + pinned pieces (Rd4/Bc7 battery), each individual drop <80 so the
   engine never recognizes the accumulating danger.

## Verification checklist (mandate)

- PGN moves: both games parse legal to the terminal position ✓ (`analysis.json`: `legal=true`).
- Evaluation perspective: side-to-move POV convention applied; mate-shift rows
  (`M-6 → M6`) confirm the sign flip across moves ✓.
- PV: recorded for every deep-dive position (`analysis.json` `deep.*.pv`) ✓.
- Source revision: `7efd0b0` (= `origin/main` tip, post PR-#12 + probe results) ✓ (`baseline.md`).
- Binary identity: frozen identity reproduced node-exact (bench `cb367fdefc74746e` /
  27,295,392 nodes, perft(5) 4,865,609) ✓ (`baseline.md`); player-binary identity of the
  external lichess-bot deployment is not obtainable from this repo (limitation, recorded);
  behavioral identity established instead (50/65 and 27/35 bestmove agreement; the
  collapse moves Qe1/Rf8/Qxg2+/g5 are the baseline engine's own deep choices).

## Corrections after Phase-2 clean-room verification (2026-12-06, append-only)

Two Phase-1 readings are **revised** by fresh-engine per-reply sweeps (see
`phase2-root-causes.md` for full evidence):

1. **Finding 1 (40.Qe1 queen-loss) revised:** `40.Qe1` was NOT a tactic-blindness blunder.
   From the position after 39...Rd2, every other White reply is **Rd1# in 1** (each
   verified by its own fresh d11 search); Qe1 is the unique move avoiding immediate mate
   (child score +350 = queen-for-rook). The engine played it correctly and the deep-dive
   PV contains the deflection. The real hjuZPsZx failure = the 33–37 activity bleed
   (0 → −281) that allowed the Rc2+/Rd2 net (RC2), amplified by clock exhaustion.
2. **Finding 3 (mate-march) refuted:** 30...Rf8 (before: all alternatives mate-in-2..4;
   Rf8 leaves no forced mate at d10 — longest resistance) and 32...Qxg2+ (delays to
   mate-in-4 vs mate-in-1..3 alternatives) were the **best defensive moves**. The engine
   correctly played to the end in lost positions. Closed (RC4, no fix).

The SQYGYC2X collapse origin (finding 2) is **confirmed and sharpened** by the depth
matrix: 29...Rh4 is objectively mated in 7 via 30.Re1!! (d12) but scores only +158 at
d10; the parent search backs up +169 where the child root at matched depth scores +676
(RC1: shallow-depth king-attack mispricing + ~500 cp search-context instability).

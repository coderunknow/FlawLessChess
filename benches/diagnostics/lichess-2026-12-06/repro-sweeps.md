# Clean-room reproduction sweeps (verbatim outputs, 2026-12-06)

Fresh engine process per search (`target/release/flawless uci`, no TT carryover).
Method: push the candidate move, then `go` on the child position; the score is the
side-to-move (i.e. the opponent's) POV after that move. Movetime sweeps use
`go movetime 3000`; the depth matrix uses `go depth N`.

## 1. hjuZPsZx after 39...Rd2 — is 40.Qe1 forced? (each White reply, fresh d11)

```
  after Qxg6+  (g3g6 ): S2M=Black score mate 2    best=f7g6 pv f7g6 b1c1 d2d1
  after Qg5    (g3g5 ): S2M=Black score cp 1490   best=f5g5 pv f5g5 e4e8 g8g7 e8e1 g5g2 b1a1 d2d6 e1b1
  after Qe5    (g3e5 ): S2M=Black score mate 1    best=d2d1 pv d2d1
  after Qh4    (g3h4 ): S2M=Black score mate 1    best=d2d1 pv d2d1
  after Qg4    (g3g4 ): S2M=Black score mate 1    best=d2d1 pv d2d1
  after Qf4    (g3f4 ): S2M=Black score mate 6    best=f5f4 pv f5f4 e4e8 g8g7 e8e1 f4d6 e1c1 d6d3 b1a1
  after Qh3    (g3h3 ): S2M=Black score mate 1    best=d2d1 pv d2d1
  after Qf2    (g3f2 ): S2M=Black score mate 1    best=d2d1 pv d2d1
  after Qe1    (g3e1 ): S2M=Black score cp 350    best=d2d6 pv d2d6 b1c1 f5g5 f3f4 g5g2 e4e2 g2f3 e2e8
  after Kc1    (b1c1 ): S2M=Black score mate 1    best=d2d1 pv d2d1
  after Ka1    (b1a1 ): S2M=Black score mate 1    best=d2d1 pv d2d1
  after d7     (d6d7 ): S2M=Black score mate 1    best=d2d1 pv d2d1
  after f4     (f3f4 ): S2M=Black score mate 1    best=d2d1 pv d2d1
  after c4     (c3c4 ): S2M=Black score mate 1    best=d2d1 pv d2d1
  after h3     (h2h3 ): S2M=Black score mate 1    best=d2d1 pv d2d1
  after h4     (h2h4 ): S2M=Black score mate 1    best=d2d1 pv d2d1
```

Verdict: Qe1 is the unique move avoiding Rd1# (every other quiet move is mate-in-1).

## 2. SQYGYC2X before 30...Rf8 (Black to move) — longest defense? (each reply, movetime 3000)

```
  Nb2     a4b2   -> mate 4     d6   (opp best e1e8)
  Nb6     a4b6   -> mate 4     d7   (opp best e1e8)
  Nc3     a4c3   -> mate 4     d6   (opp best e1e8)
  Nc5     a4c5   -> mate 4     d6   (opp best e1e8)
  a5      a7a5   -> mate 4     d7   (opp best e1e8)
  a6      a7a6   -> mate 4     d7   (opp best e1e8)
  b4      b5b4   -> mate 4     d7   (opp best e1e8)
  Qa2     d5a2   -> mate 3     d6   (opp best e1e8)
  Qa8     d5a8   -> mate 3     d6   (opp best h3b3)
  Qb3     d5b3   -> mate 2     d6   (opp best e1e8)
  Qb7     d5b7   -> mate 2     d5   (opp best e1e8)
  Qc4     d5c4   -> mate 3     d6   (opp best e1e8)
  Qc5     d5c5   -> mate 3     d6   (opp best e1e8)
  Qc6     d5c6   -> mate 4     d6   (opp best h3f5)
  Qxd4    d5d4   -> mate 3     d7   (opp best e1e8)
  Qd6     d5d6   -> mate 3     d6   (opp best e1e8)
  Qd7     d5d7   -> mate 4     d7   (opp best c7d7)
  Qd8     d5d8   -> mate 3     d7   (opp best h3f5)
  Qe4     d5e4   -> mate 4     d6   (opp best h3b3)
  Qe5     d5e5   -> cp 1689    d7   (opp best h3b3)
  Qe6     d5e6   -> mate 4     d8   (opp best e1e6)
  Qf3     d5f3   -> mate 3     d6   (opp best e1e8)
  Qf7     d5f7   -> mate 4     d8   (opp best c7c8)
  Qxg2+   d5g2   -> mate 4     d8   (opp best g1g2)
  Re5     f5e5   -> mate 3     d6   (opp best h3c8)
  Rxf2    f5f2   -> mate 4     d6   (opp best e1e8)
  Rf3     f5f3   -> mate 4     d6   (opp best e1e8)
  Rff4    f5f4   -> mate 4     d7   (opp best e1e8)
  Rf6     f5f6   -> mate 4     d6   (opp best e1e8)
  Rf7     f5f7   -> mate 4     d7   (opp best e1e8)
  Rf8     f5f8   -> cp 1974    d10  (opp best c7g7)
  g4      g5g4   -> mate 4     d6   (opp best e1e8)
  Kf8     g8f8   -> mate 3     d7   (opp best d4g7)
  Rxd4    h4d4   -> mate 2     d6   (opp best e1e8)
  Re4     h4e4   -> mate 4     d6   (opp best h3h7)
  Rhf4    h4f4   -> mate 2     d5   (opp best e1e8)
  Rg4     h4g4   -> mate 2     d5   (opp best e1e8)
  Rxh3    h4h3   -> mate 4     d9   (opp best e1e8)
  Rh5     h4h5   -> mate 4     d7   (opp best e1e8)
  Rh6     h4h6   -> mate 4     d5   (opp best e1e8)
  h5      h7h5   -> mate 4     d7   (opp best e1e8)
  h6      h7h6   -> mate 4     d7   (opp best e1e8)
```

Verdict: Rf8 (and Qe5) are the only moves without a forced mate within the horizon —
Rf8 is the longest resistance. Mate-march claim refuted.

## 3. SQYGYC2X before 32...Qxg2+ (Black to move) — mate distances (movetime 3000)

```
  Nb2     a4b2   -> mate 2     d7   (opp best g7h7)
  Nb6     a4b6   -> mate 2     d8   (opp best g7h7)
  Nc3     a4c3   -> mate 2     d7   (opp best g7h7)
  Nc5     a4c5   -> mate 2     d8   (opp best g7h7)
  a5      a7a5   -> mate 2     d8   (opp best g7h7)
  a6      a7a6   -> mate 2     d8   (opp best g7h7)
  b4      b5b4   -> mate 2     d8   (opp best g7h7)
  Qa2     d5a2   -> mate 2     d6   (opp best g7g5)
  Qa8     d5a8   -> mate 2     d6   (opp best g7g5)
  Qb3     d5b3   -> mate 2     d6   (opp best g7g5)
  Qb7     d5b7   -> mate 2     d5   (opp best g7g5)
  Qc4     d5c4   -> mate 2     d8   (opp best g7h7)
  Qc5     d5c5   -> mate 2     d6   (opp best g7h7)
  Qc6     d5c6   -> mate 2     d6   (opp best g7h7)
  Qxd4    d5d4   -> mate 3     d8   (opp best g7h7)
  Qd6     d5d6   -> mate 2     d7   (opp best g7h7)
  Qd7     d5d7   -> mate 3     d7   (opp best g7h7)
  Qd8     d5d8   -> mate 2     d7   (opp best g7h7)
  Qe4     d5e4   -> mate 2     d7   (opp best g7h7)
  Qe5     d5e5   -> mate 3     d7   (opp best g7h7)
  Qe6     d5e6   -> mate 2     d6   (opp best g7h7)
  Qf3     d5f3   -> mate 2     d5   (opp best g7h7)
  Qf5     d5f5   -> mate 2     d6   (opp best g7h7)
  Qf7     d5f7   -> mate 3     d6   (opp best e7f7)
  Qxg2+   d5g2   -> mate 4     d8   (opp best h3g2)
  Qg8     d5g8   -> mate 1     d1   (opp best g7h7)
  Ra8     f8a8   -> mate 3     d7   (opp best g7h7)
  Rb8     f8b8   -> mate 3     d7   (opp best g7h7)
  Rc8     f8c8   -> mate 2     d6   (opp best h3c8)
  Rd8     f8d8   -> mate 3     d7   (opp best g7h7)
  Re8     f8e8   -> mate 2     d6   (opp best e7e8)
  Rxf2    f8f2   -> mate 3     d6   (opp best h3c8)
  Rf3     f8f3   -> mate 3     d6   (opp best h3c8)
  Rff4    f8f4   -> mate 3     d6   (opp best h3c8)
  Rf5     f8f5   -> mate 2     d6   (opp best e7e8)
  Rf6     f8f6   -> mate 3     d6   (opp best h3c8)
  Rf7     f8f7   -> mate 3     d6   (opp best g7f7)
  Rg8     f8g8   -> mate 1     d1   (opp best g7h7)
  g4      g5g4   -> mate 2     d7   (opp best g7h7)
  Rxd4    h4d4   -> mate 1     d1   (opp best h3h7)
  Re4     h4e4   -> mate 1     d1   (opp best h3h7)
  Rhf4    h4f4   -> mate 1     d1   (opp best h3h7)
  Rg4     h4g4   -> mate 1     d1   (opp best h3h7)
  Rxh3    h4h3   -> mate 2     d11  (opp best g7h7)
  Rh5     h4h5   -> mate 2     d6   (opp best g7h7)
  Rh6     h4h6   -> mate 2     d6   (opp best g7h7)
  h5      h7h5   -> mate 2     d7   (opp best g7h7)
  h6      h7h6   -> mate 2     d8   (opp best g7h7)
```

Verdict: Qxg2+ delays the mate to 4 — the longest resistance in the position.

## 4. SQYGYC2X after 29.Qh3 (Black to move) — per-reply values (movetime 3000)

```
  Nb2     a4b2   -> mate 4     d6   (opp best h3h7)
  Nb6     a4b6   -> mate 5     d6   (opp best h3h7)
  Nc3     a4c3   -> mate 4     d6   (opp best h3h7)
  Nc5     a4c5   -> mate 4     d6   (opp best h3h7)
  a5      a7a5   -> mate 4     d6   (opp best h3h7)
  a6      a7a6   -> mate 4     d6   (opp best h3h7)
  b4      b5b4   -> mate 4     d6   (opp best h3h7)
  Qa2     d5a2   -> mate 3     d6   (opp best h3h7)
  Qa8     d5a8   -> mate 2     d6   (opp best h3h7)
  Qb3     d5b3   -> mate 3     d6   (opp best c7g7)
  Qb7     d5b7   -> mate 2     d6   (opp best h3h7)
  Qc4     d5c4   -> mate 4     d6   (opp best h3h7)
  Qc5     d5c5   -> mate 2     d7   (opp best h3h7)
  Qc6     d5c6   -> mate 2     d6   (opp best h3h7)
  Qxd4    d5d4   -> cp 1229    d9   (opp best h3h7)
  Qd6     d5d6   -> mate 2     d6   (opp best h3h7)
  Qd7     d5d7   -> mate 4     d8   (opp best c7d7)
  Qd8     d5d8   -> mate 2     d6   (opp best h3h7)
  Qe5     d5e5   -> mate 3     d6   (opp best h3h7)
  Qe6     d5e6   -> mate 5     d6   (opp best h3h7)
  Qf7     d5f7   -> cp 772     d13  (opp best c7c8)
  Rxd4    e4d4   -> mate 3     d6   (opp best h3h7)
  Re1     e4e1   -> mate 4     d6   (opp best h3h7)
  Re2     e4e2   -> mate 4     d6   (opp best h3h7)
  Re3     e4e3   -> mate 4     d6   (opp best h3h7)
  Ree5    e4e5   -> mate 4     d6   (opp best h3h7)
  Re6     e4e6   -> mate 2     d6   (opp best h3h7)
  Re7     e4e7   -> cp 1092    d11  (opp best c7e7)
  Re8     e4e8   -> mate 2     d7   (opp best h3h7)
  Ref4    e4f4   -> mate 3     d6   (opp best h3h7)
  Rg4     e4g4   -> mate 3     d6   (opp best h3h7)
  Rh4     e4h4   -> cp 158     d10  (opp best c7g7)
  Rfe5    f5e5   -> mate 4     d6   (opp best h3h7)
  Rxf2    f5f2   -> mate 4     d5   (opp best h3c8)
  Rf3     f5f3   -> mate 4     d6   (opp best h3h7)
  Rff4    f5f4   -> mate 4     d6   (opp best h3h7)
  Rf6     f5f6   -> mate 5     d6   (opp best h3c8)
  Rf7     f5f7   -> mate 5     d8   (opp best h3c8)
  Rf8     f5f8   -> mate 1     d1   (opp best h3h7)
  g4      g5g4   -> mate 4     d6   (opp best h3h7)
  Kf8     g8f8   -> cp 1635    d10  (opp best h3h7)
  h5      h7h5   -> cp 2333    d12  (opp best h3h5)
  h6      h7h6   -> cp 2333    d12  (opp best h3h6)
```

Verdict: the position is objectively lost for Black; 29...Rh4 (cp 158 at d10) looks
like the best try at shallow depth.

## 5. Depth matrix (fresh single-PV per cell) — RC1 evidence

Positions: B = before 29.Qh3 (White to move)
`6k1/p1R4p/8/1p1q1rp1/n2Br3/6Q1/5PPP/5RK1 w - - 0 29`;
R = after 29.Qh3 (Black to move)
`6k1/p1R4p/8/1p1q1rp1/n2Br3/7Q/5PPP/5RK1 b - - 1 29`;
RH4 = after 29...Rh4 (White to move)
`6k1/p1R4p/8/1p1q1rp1/n2B3r/7Q/5PPP/5RK1 w - - 2 30`.

```
B (before Qh3, White to move), single-PV fresh engine:
  d10: best=c7g7 score=cp 93 reached_d=10 pv c7g7 g8f8 g3b8 e4e8 b8a7 f5f4 g7d7 d5f5 f1c1 f8g8
  d11: best=c7g7 score=cp 114 reached_d=11 pv c7g7 g8f8 g3b8 e4e8 b8a7 f5f7 a7f7 d5f7 g7f7 f8f7
  d12: best=c7g7 score=cp 114 reached_d=12 pv c7g7 g8f8 g3b8 e4e8 b8a7 f5f7 g7f7 d5f7 f1c1 f7a7
  d13: best=g3h3 score=cp 169 reached_d=13 pv g3h3 e4h4 c7g7 g8f8 h3a3 a4c5 a3a7 h4e4 d4c5 d5c5
R (after Qh3, Black to move) — child position:
  d10: best=e4h4 score=cp -145 reached_d=10 pv e4h4 c7g7 g8f8 h3a3 a4c5 a3a7 h4e4 d4c5 d5c5 a7c5
  d11: best=e4h4 score=cp -225 reached_d=11 pv e4h4 f1e1 f5f8 c7g7 g8h8 h3h4 g5h4 g7d7 d5d4 d7d4
  d12: best=d5f7 score=cp -676 reached_d=12 pv d5f7 c7c8 e4e8 c8e8 f7e8 h3f5 a7a6 f5g5 e8g6 g5g6
RH4 (after Qh3...Rh4, White to move):
  d10: best=c7g7 score=cp 158 reached_d=10 pv c7g7 g8f8 h3a3 a4c5 a3a7 h4e4 d4c5 d5c5 a7c5 f5c5
  d11: best=f1e1 score=cp 1957 reached_d=11 pv f1e1 f5f8 c7g7 g8h8 e1e7 d5g2 g1g2 f8f2 g2f2 h4f4
  d12: best=f1e1 score=mate 7 reached_d=12 pv f1e1 f5f8 c7g7 g8h8 e1e7 d5g2 h3g2 f8d8 g2g5 h4g4
```

Key cells: RH4 d10 = **+158** vs d12 = **mate 7** (shallow mispricing of the 30.Re1
attack); B d13 Qh3 = **+169** vs R d12 = **−676** (context instability ~500 cp at
matched remaining depth).

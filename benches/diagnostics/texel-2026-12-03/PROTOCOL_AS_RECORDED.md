# Texel protocol (fixed before any held-out result is seen)

Corpus: benches/evidence counted games, deduplicated by SHA-256 of move list, flag/engine_error excluded.
Split by game hash: train 70% / val 15% / heldout 15%. Positions: ply>=8, every 2nd ply, not in check.
Model: p_white = sigmoid(c * S / 400 * ln10)  where S = sum_i w_i * x_i + w_tempo * tempo_white
  x_i = (phase*mg_i + (24-phase)*eg_i)/24 for the 12 engine terms (white-POV, pre-fortress; fortress never fires here)
  tempo_white = +12 if white to move else -12.
Fit on train only: c and w (13 params), penalty lambda * sum (w-1)^2 (c unpenalised). Start w=1.
Lambda chosen on VAL from grid {0, 1e2, 1e3, 1e4} by val log-loss.
Decision rule (set now): tuned weights are accepted for a match stage only if
  (a) val log-loss improves over baseline (w=1, same c fit on train), AND
  (b) heldout log-loss improves, AND
  (c) game-clustered bootstrap (2000 resamples) 95% CI of heldout mean loss difference excludes 0 on the improving side.
Otherwise: report as no evidence of improvement; no engine change.
Sensitivity (reported, not used for selection): flag-terminated games included; self-play-only subset.

## Dated amendment (made after the first fit, before any held-out evaluation)
The pre-registered lambda grid {0,1e2,1e3,1e4} is mis-scaled: the loss is a per-position mean (~0.6),
so lambda>=100 pins all weights at 1.0 and the grid tests only "unpenalised vs no change".
Amended grid for selection on VAL only: {0, 1e-4, 1e-3, 1e-2, 1e-1, 1}. Held-out is reported for every
lambda but not used for selection. Original grid results are retained in fit_result_v1.json.

## Dated correction (BUG, found before any valid result)
Corpus v1 sampled only even ply counts after pushing the move, so every sampled position had White to move
(verified: 272883/272883 side-to-move = w). The v1 fit is INVALID and is not reported. Its files are kept in
/tmp/texel/invalid_v1/ for audit only. Also, the v1 reconstruction check covered only White-to-move rows.
Corrected sampling: every 3rd ply from ply 8 (mixes both parities), quiet positions, same split rule.
The reconstruction check is re-run on the corrected corpus and must cover both sides to move.

## Variant B (pre-registered after observing the unconstrained held-out result; held-out is now spent for selection)
Reason: unconstrained fit gives material weight 0.68 (changes search scale) and PST weight -0.74 (sign implausible,
driven by the king table; corr(king mg PST, outcome) = -0.157, rook PST +0.22).
Variant B: material weight FIXED at 1 (c absorbs global scale), all other weights in [0,3] (box bounds), tempo free in [0,3].
Selection: 5-fold GAME-grouped cross-validation on train+val (by game hash). lambda in {0, 1e-3, 1e-2} by out-of-fold loss.
Acceptance for a match: out-of-fold loss improves over baseline (w=1, c fit per fold) in every fold, and the CI of the
per-fold paired difference (game-clustered bootstrap) excludes 0. Held-out is reported once as a final check, flagged as post-selection.

## Dated correction (LABEL error, found before any engine change)
The fit labels were assigned by memory and two are wrong. Engine term order (TERM_NAMES) is:
 0 material, 1 pst, 2 mobility, 3 passed, 4 pawn_structure, 5 rook_file, 6 space, 7 outpost, 8 bishop_pair,
 9 king_safety, 10 king_danger, 11 king_attack.
Fit column 3 = passed (not "pawns"); fit column 5 = rook_file (not king_safety); fit column 9 = king_safety (not rook).
The fitted VALUES are correct (they were learned by column position). Consequences:
 - The "king_safety weight 3.0" is a rook_file weight of 3.0 (rook_file is default-ON).
 - king_safety, king_danger, king_attack, pawn_structure are identically zero in the corpus (MODULE_TERMS
   lists king_safety/king_danger/king_attack as OPT-IN, so they are off by default). Their weights are unidentified.
 - Earlier notes saying those terms are default-on are wrong for king_safety/king_danger/king_attack.

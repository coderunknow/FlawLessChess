# Texel outcome fit, 2026-12-03 (diagnostic record, not evidence of strength)

Files:
- `PROTOCOL_AS_RECORDED.md`: the protocol as it was written during the work, including its dated amendments and corrections. Kept verbatim; the consolidated protocol is `docs/TEXEL_2026-12-03.md`.
- `build_manifest.json`: corpus counts (dedupe, split, sampling rule).
- `features_manifest.json`: exact reconstruction of the engine total from `flawless features`, both sides to move.
- `fit_result.json`: 5-fold game-grouped CV over lambda, chosen lambda, weights (float and milli), held-out check and game-clustered bootstrap.
- `match-summaries/`: fixed-node paired matches (30k nodes, 50 opening pairs, batch A). Game logs are not stored.

Reproduce the corpus and fit: `scripts/texel_fit.py build|features|fit` (see the script header). The corpus itself is not
committed; it is derived from `benches/evidence` and is reproducible from the stated rule.

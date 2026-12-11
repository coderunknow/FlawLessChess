# A/B — has_legal_move evasion prefilter (2026-12-10, run 5)

## Arms

| Arm | Tree | Binary SHA-256 |
|---|---|---|
| A (baseline for this run) | `e2af65b` — the immediately preceding landed tree, i.e. the state measured in `benches/nps-ab-2026-12-10-3/` | `511dbc7c76bf3ced547c23b6a5fca525f450f09b594dbbf1c268c880e1acc77d` |
| B (candidate) | this run's tree: `has_legal_move` shares `keeps_legal`/`LegalCtx` with the two legal generators, plus the double-check mask | `b80ee2b15383ccec9b7690ea4666d662b377ae0633cc81a61fd08b3a9f738613` |

Protocol is identical to run 3 (and the same script shape): 8 pairs, `taskset -c 0`, within-pair
order alternated (A B / B A), full `bench` (12 positions, depth 10, 1 thread, 16 MiB hash) per
sample, one sample per arm per pair. Nothing else ran on the machine during the run.

## Result

| Metric | Value |
|---|---|
| mean delta | **+2.65% nps** |
| median delta | +2.30% |
| pairwise wins | **8/8** (min +1.36%, max +4.37%) |
| value identity | `a5705924fdd4b5d1` + 28,293,211 nodes in all 16 runs |

Pair deltas: +1.55, +4.37, +3.91, +2.32, +1.36, +2.28, +1.71, +3.67 (%).

This is the immediately preceding run's baseline, as required: arm A IS the tree shipped in run 3,
so the two measurements compose rather than replace each other (+15.49% over `b4ca652`, then
+2.65% over that).

## Reproducibility

The identical protocol was run twice on the same two binaries (`benches/nps-ab-2026-12-10-4/` is
the first pass, kept for the record):

| Pass | mean | median | wins |
|---|---|---|---|
| `…-4` | +2.90% | +3.05% | 7/8 (one −1.89% pair) |
| `…-5` | +2.65% | +2.30% | 8/8 |

Both passes agree on the direction and the magnitude; the single negative pair in the first pass is
sandbox drift (the same pair is the one where both arms were slowest, 620k/636k nps — the machine
slowed down for both, and the ordering of a pair is not perfectly simultaneous).

## What changed to produce it

`has_legal_move` made and unmade candidates that `generate_legal` had already been proven to reject
without touching the position: it carried its own `HasLegalCtx` with only the pin/king/ep rule and
no evasion knowledge. Per bench run it probes 67,230,060 candidates (2.38 per node). It now uses the
same `keeps_legal` as both legal generators, so the single-check ray test and the double-check test
apply there too. `HasLegalCtx` is deleted (one context type, one rule).

The double-check mask is the second half: while in double check only king moves can be legal, and
that fact is known from the single `attackers_to` scan the ray computation already performs, so it
costs one `count_ones` and rejects every non-king candidate in those nodes.

## Negative signals kept

- The gain is small because `has_legal_move` calls are dominated by nodes that are NOT in check
  (`has_legal_move` runs 0.70×/node, mostly at quiescence leaves where the king is safe), and those
  candidates were already taking the no-make/unmake fast path.
- The double-check half concerns only 0.3 M of 149.8 M candidates per run; it cannot be isolated in
  the wall number, and it is claimed as a work reduction pinned by tests, not as a measured win.

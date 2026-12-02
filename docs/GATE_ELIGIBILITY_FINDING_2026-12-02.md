# Anchor eligibility for the rating gate — measured state, and a correction

Computed 2026-12-02 ~00:15Z with `scripts/rating_estimator.py` (no hand
arithmetic) against the registered plan in `benches/gate-plan.json`.

> **Correction (this file replaced an earlier, wrong version).** An earlier draft
> of this note claimed the gate could not pass "even with all ten sets" because
> only two anchors were jointly eligible. That was wrong, and the error is worth
> naming: I loaded only the anchors that already had canonical evidence (four per
> batch) instead of the **five per batch that the plan registers**, so I never
> evaluated `akimbo-0.1.1` in batch B or `topple-0.2.1` in batch A — the two the
> campaign is currently collecting. I then generalised a conclusion from the
> subset. The numbers below replace it.

## The registered design

`benches/gate-plan.json` registers the **same five anchors in both batches**:
`akimbo-0.1.1`, `topple-0.1.1`, `topple-0.2.1`, `wowl-1.3.7`, `wyldchess-1.1`.
Two of those ten cells are still being collected:

| batch | missing set |
| --- | --- |
| A | `topple-0.2.1` (232/240, 8 games outstanding) |
| B | `akimbo-0.1.1` (rev 75, 60 shards, running) |

## Measured eligibility now

Batch A (4 sets present): `theta = 2344.36`
| anchor | score | eligible |
| --- | --- | --- |
| `wowl-1.3.7` | 1.0000 | **no — boundary** |
| `wyldchess-1.1` | 0.8229 | yes |
| `topple-0.1.1` | 0.3104 | yes |
| `akimbo-0.1.1` | 0.2417 | yes |

Batch B (4 sets present): `theta = 2272.13`
| anchor | score | eligible |
| --- | --- | --- |
| `wowl-1.3.7` | 0.9938 | **no — boundary** |
| `wyldchess-1.1` | 0.7792 | yes |
| `topple-0.1.1` | 0.2750 | yes |
| `topple-0.2.1` | 0.1500 | yes |

Each batch **already** has three eligible anchors. The gate's first conjunction
counts anchors eligible in *both* batches, and that set is currently
`['topple-0.1.1', 'wyldchess-1.1']` — two, because `akimbo-0.1.1` has no batch-B
evidence yet and `topple-0.2.1` has no batch-A evidence yet. That is the only
reason the check fails today, and it is exactly what the running campaign fixes.

## What the campaign delivers, and the residual risk

When both sets land:

* `akimbo-0.1.1` gains batch B — eligible in A already, so it joins the joint set
  **if** its batch-B score is not boundary.
* `topple-0.2.1` gains batch A — eligible in B already, so it joins the joint set
  **if** its batch-A score is not boundary.

Either one alone lifts the joint count to 3. Both would give 4. The residual risk
is real but bounded and now specific: `akimbo-0.1.1`'s batch-A score is 0.2417
and `topple-0.2.1`'s batch-B score is 0.1500, i.e. both sit in the low-score
regime where bootstrap replicates are most likely to hit the `-inf` boundary. If
**both** new sets are boundary-excluded, the joint count stays at 2 and the gate
fails — and only then would a nearer calibrated anchor be needed, under a fresh
preregistration (§9.4), not a threshold change.

So the accurate statement is: **completion is very likely sufficient, with one
identifiable failure mode**, rather than the earlier claim that completion could
not help. I have not attempted to predict which way the two new scores land; that
is what the evidence is for.

## Also measured: `wowl-1.3.7` cannot be fixed by more games of the same design

It scores 1.0000 in A and 0.9938 in B — 240/240 and ~238.5/240. At that score the
Elo difference is non-finite, and the protocol's registered treatment is to
exclude it and replace it with a **nearer** anchor. Running more games against
the same opponent would not change this; only a stronger opponent would. That is
a pool-design observation for the campaign owner, not an action this session may
take, and it is not currently blocking because the other four anchors suffice
once the campaign completes.

## What this does not change

No threshold, seed, sample requirement, anchor eligibility rule or acceptance
criterion was modified. The estimator was not touched. The correction here is to
my own analysis, and the earlier version of this file is superseded rather than
silently edited, so the error remains auditable.
